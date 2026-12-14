import re

import pytest

from utils.binary_install import install_binary, uninstall_binary
from utils.env import install_config
from utils.shell import port_listening, process_cmdline, run, wait_until

pytestmark = [
    getattr(pytest.mark, "openan-installation"),
    pytest.mark.online,
    pytest.mark.P1,
    pytest.mark.full,
]

# The summary names each started service with its local address and the unit
# that manages it. registry-center and orchestration-center run as systemd
# units, so a process id is not stable across restarts and is not printed;
# nginx is started directly and is reported with its process id.
SUMMARY_UNITS = (
    (r"registry-center:\s+http://127\.0\.0\.1:5000\s+\(systemd: (openan-registry-center\.service)\)", 5000),
    (r"orchestration backend:\s+http://127\.0\.0\.1:5001\s+\(systemd: (openan-orchestration-center\.service)\)", 5001),
)
SUMMARY_PIDS = r"nginx \(public entry\):\s+https://\S+\s+\(PID: (\d+)\)"


@getattr(pytest.mark, "DFX-openan-installation-testability-002")
@getattr(pytest.mark, "26-winter")
def test_binary_install_exposes_pids_and_logs_for_external_state_identification(require_profile, cleanup):
    require_profile("online-vm")
    cfg = install_config()
    cleanup.add("binary uninstall", uninstall_binary, cfg)
    install = install_binary(cfg, evidence_stem="testability-002")
    assert install.exit_code == 0, install.output
    for pattern, port in SUMMARY_UNITS:
        match = re.search(pattern, install.output)
        assert match, f"install summary lacks the unit line for {pattern!r}:\n{install.output[-1500:]}"
        unit = match.group(1)
        state = run(["systemctl", "is-active", unit], timeout=30)
        assert state.stdout.strip() == "active", f"{unit} is not active after the install: {state.stdout.strip()}"
        # orchestration-center keeps starting after install.sh has printed its
        # summary, so the listening port is polled instead of sampled once.
        assert wait_until(lambda p=port: port_listening(p), timeout=120), (
            f"port {port} of {unit} is not listening after the install"
        )
    nginx = re.search(SUMMARY_PIDS, install.output)
    assert nginx, f"install summary lacks the PID line for nginx:\n{install.output[-1500:]}"
    cmdline = process_cmdline(nginx.group(1))
    assert "nginx: master" in cmdline, f"PID {nginx.group(1)} is not an nginx process: {cmdline!r}"
    assert "agents examples server:" not in install.output, install.output[-1500:]
    # The services run as systemd units, so the summary stops them with systemctl.
    assert "To stop all: sudo systemctl stop openan-registry-center.service openan-orchestration-center.service" in (
        install.output
    ), install.output[-1500:]
    logs = [cfg.binary_dir / "registry-center" / "registry-center.log",
            cfg.binary_dir / "orchestration-center" / "backend.log"]
    assert wait_until(
        lambda: all(path.is_file() and path.stat().st_size > 0 for path in logs), timeout=120
    ), [f"{path} missing or empty" for path in logs if not path.is_file() or path.stat().st_size == 0]
    uninstall = uninstall_binary(cfg)
    assert uninstall.exit_code == 0, uninstall.output
