import subprocess
import sys

import pytest

from utils.binary_install import install_binary, uninstall_binary
from utils.env import install_config
from utils.shell import listening_pids, port_listening, wait_until

pytestmark = [
    getattr(pytest.mark, "openan-installation"),
    pytest.mark.online,
    pytest.mark.P1,
    pytest.mark.full,
]

CONFLICT_PORT = 5000


def _start_placeholder() -> subprocess.Popen:
    return subprocess.Popen(
        [sys.executable, "-m", "http.server", str(CONFLICT_PORT), "--bind", "127.0.0.1"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


@getattr(pytest.mark, "DFX-openan-installation-reliability-003")
@getattr(pytest.mark, "26-winter")
def test_port_conflict_is_detected_and_cleared_before_service_start(require_profile, cleanup):
    """An occupied service port makes the installer stop without touching the listener.

    The installer does not own the process that holds the port, so it refuses
    to start the service on it and leaves the process running. The case name
    is the identifier of the test case table.
    """
    require_profile("online-vm")
    cfg = install_config()
    placeholder = _start_placeholder()
    cleanup.add("stop placeholder", placeholder.kill)
    assert wait_until(lambda: bool(listening_pids(CONFLICT_PORT)), timeout=30), (
        "the placeholder did not start listening on port 5000"
    )
    placeholder_pid = str(placeholder.pid)
    assert placeholder_pid in listening_pids(CONFLICT_PORT)
    cleanup.add("binary uninstall", uninstall_binary, cfg)
    install = install_binary(cfg, evidence_stem="reliability-003")
    assert install.exit_code != 0, f"the installer did not refuse the occupied port:\n{install.output[-2000:]}"
    assert "registry-center port 5000 is already occupied; refusing to kill its listener" in install.output, install.output[-2000:]
    assert f"Occupying PID(s): {placeholder_pid}" in install.output, install.output[-2000:]
    assert placeholder.poll() is None, "the installer stopped the process that holds port 5000"
    assert listening_pids(CONFLICT_PORT) == {placeholder_pid}, (
        f"port 5000 owners after the refused install: {sorted(listening_pids(CONFLICT_PORT))}"
    )
    assert not port_listening(5001), "the installer started a service although it refused the occupied port"
    uninstall = uninstall_binary(cfg)
    assert uninstall.exit_code == 0, uninstall.output
    # The installer leaves the listener alone, so this case owns its removal:
    # cleanup actions only run for a failed case.
    placeholder.kill()
    placeholder.wait(timeout=30)
    assert not wait_until(lambda: bool(listening_pids(CONFLICT_PORT)), timeout=1) and not port_listening(CONFLICT_PORT), (
        "port 5000 is still in use after the placeholder was stopped"
    )
