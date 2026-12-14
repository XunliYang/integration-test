import re

import pytest

from utils.binary_install import (
    component_has_runtime_files,
    install_binary,
    registry_get_status,
    uninstall_binary,
    orchestration_headers,
    wait_orchestration_up,
    wait_registry_up,
)
from utils.env import install_config
from utils.shell import http_status, port_listening

pytestmark = [
    getattr(pytest.mark, "openan-installation"),
    pytest.mark.online,
    pytest.mark.P0,
    pytest.mark.smoke,
]

# The summary lists every started service with its local address and, for the
# systemd-managed services, the unit that runs it; nginx is reported with its
# process id.
SUMMARY_SERVICES = (
    r"registry-center:\s+http://127\.0\.0\.1:5000\s+\(systemd: openan-registry-center\.service\)",
    r"orchestration backend:\s+http://127\.0\.0\.1:5001\s+\(systemd: openan-orchestration-center\.service\)",
    r"nginx \(public entry\):\s+https://\S+\s+\(PID: \d+\)",
)


@getattr(pytest.mark, "FIT-openan-installation-binary-install-001")
@getattr(pytest.mark, "26-winter")
def test_one_click_install_full_stack_ready(require_profile, cleanup):
    require_profile("online-vm")
    cfg = install_config()
    cleanup.add("binary uninstall", uninstall_binary, cfg)
    install = install_binary(cfg, evidence_stem="binary-install-001")
    assert install.exit_code == 0, install.output
    for service in SUMMARY_SERVICES:
        assert re.search(service, install.output), (
            f"install summary lacks the service line {service!r}:\n{install.output[-1500:]}"
        )
    assert "agents examples server:" not in install.output, (
        "sample agents server started although --sample was not given"
    )
    wait_registry_up()
    assert http_status("https://127.0.0.1/") == "200"
    # nginx proxies /registry/ -> registry:5000/ and /api/orchestrate/ -> oc:5001/,
    # but neither backend serves a root route; the reachable endpoints are the
    # registry query API and the orchestration templates list.
    assert registry_get_status("https://127.0.0.1/registry/rest/v1/registry-center/agent-cards") == "200"
    # orchestration-center keeps starting after install.sh has printed its
    # summary, so nginx answers 502 for it until the backend is up.
    wait_orchestration_up()
    assert http_status("https://127.0.0.1/api/orchestrate/rest/v1/orchestrate/templates", headers=orchestration_headers(cfg)) == "200"
    uninstall = uninstall_binary(cfg)
    assert uninstall.exit_code == 0, uninstall.output
    assert not port_listening(5000)
    assert not port_listening(5001)
    assert not port_listening(443)
    assert not component_has_runtime_files(cfg, "registry-center")
    assert not component_has_runtime_files(cfg, "orchestration-center")


@getattr(pytest.mark, "FIT-openan-installation-binary-components-001")
@getattr(pytest.mark, "26-winter")
def test_reg_only_install_deploys_registry_center_alone(require_profile, cleanup):
    require_profile("online-vm")
    cfg = install_config()
    cleanup.add("binary uninstall", uninstall_binary, cfg)
    install = install_binary(cfg, "--reg", evidence_stem="binary-components-001")
    assert install.exit_code == 0, install.output
    wait_registry_up()
    assert not port_listening(5001)
    assert not port_listening(443)
    assert not component_has_runtime_files(cfg, "orchestration-center")
    uninstall = uninstall_binary(cfg)
    assert uninstall.exit_code == 0, uninstall.output
    assert not port_listening(5000)
