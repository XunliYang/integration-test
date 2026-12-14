import os
import pathlib
import shutil

import pytest

from utils.binary_install import (
    SAMPLE_AGENTS_PORTS,
    UNINSTALL_PORTS,
    component_has_runtime_files,
    install_binary,
    keep_sample_server_state,
    llm_answers,
    uninstall_binary,
    wait_orchestration_up,
    wait_registry_up,
)
from utils.env import install_config
from utils.shell import file_sha256, http_status, port_listening, run, run_interactive, wait_until

pytestmark = [
    getattr(pytest.mark, "openan-installation"),
    pytest.mark.online,
]

TOOL_COMMANDS = (
    ("python3", "--version", (".python3.12/python/bin/python3",)),
    ("node", "-v", (".node/bin/node",)),
    ("nginx", "-v", ("/usr/sbin/nginx", "/sbin/nginx")),
)


def _resolve_tool(name: str, *fallbacks: pathlib.Path) -> str:
    found = shutil.which(name)
    if found:
        return found
    for candidate in fallbacks:
        if os.access(candidate, os.X_OK):
            return str(candidate)
    pytest.fail(f"environment tool {name} is not on PATH and not found in {[str(item) for item in fallbacks]}")


def _install_full_stack(cfg, *, start_sample: bool = False) -> str:
    # The sample agents call the chat model, so an install that starts the
    # examples server also configures the LLM.
    answers = llm_answers(cfg, start_sample=True, both_projects=True) if start_sample else None
    install = install_binary(cfg, answers=answers)
    assert install.exit_code == 0, install.output
    # The install script backgrounds the services and exits before they bind;
    # wait until the data-plane ports are listening so a subsequent uninstall
    # can find and kill them (otherwise its port scan skips them).
    assert wait_until(lambda: port_listening(5000) and port_listening(5001), timeout=120), (
        "services did not start listening within 120s of install"
    )
    return install.output


@getattr(pytest.mark, "DFX-openan-installation-serviceability-001")
@getattr(pytest.mark, "26-winter")
@pytest.mark.P0
@pytest.mark.smoke
def test_binary_rerun_keeps_certificates_idempotent(require_profile, cleanup):
    require_profile("online-vm")
    cfg = install_config()
    cleanup.add("binary uninstall", uninstall_binary, cfg)
    _install_full_stack(cfg)
    # The installer keeps the certificate of the public entry under
    # /etc/nginx/ssl and the PKI that the services use to authenticate each
    # other under /etc/nginx/pki/<role>. Re-running the installer must not
    # regenerate any of them.
    cert_paths = sorted(
        str(item)
        for directory in ("/etc/nginx/ssl", "/etc/nginx/pki")
        for item in pathlib.Path(directory).rglob("*")
        if item.is_file()
    )
    assert cert_paths, "no certificate files found under /etc/nginx/ssl or /etc/nginx/pki after the install"
    hashes_before = {path: file_sha256(path) for path in cert_paths}
    rerun = install_binary(cfg, evidence_stem="serviceability-001")
    assert rerun.exit_code == 0, rerun.output
    wait_registry_up()
    hashes_after = {path: file_sha256(path) for path in cert_paths}
    assert hashes_after == hashes_before, f"certificate files changed after re-run: {cert_paths}"
    assert sorted(str(item) for directory in ("/etc/nginx/ssl", "/etc/nginx/pki")
                  for item in pathlib.Path(directory).rglob("*") if item.is_file()) == cert_paths, (
        "the set of certificate files changed after re-run"
    )
    uninstall = uninstall_binary(cfg)
    assert uninstall.exit_code == 0, uninstall.output


@getattr(pytest.mark, "DFX-openan-installation-serviceability-003")
@getattr(pytest.mark, "26-winter")
@pytest.mark.P0
@pytest.mark.smoke
def test_uninstall_force_removes_artifacts_keeps_tools(require_profile, cleanup):
    require_profile("online-vm")
    cfg = install_config()
    cleanup.add("binary uninstall", uninstall_binary, cfg)
    output = _install_full_stack(cfg, start_sample=True)
    keep_sample_server_state("serviceability-003", output)
    assert "agents examples server:" in output, f"sample agents server was not started:\n{output[-1500:]}"
    assert wait_until(lambda: all(port_listening(port) for port in SAMPLE_AGENTS_PORTS), timeout=120), (
        "sample agents server did not open all of its ports (8904, 26335, 26336)"
    )
    uninstall = uninstall_binary(cfg)
    assert uninstall.exit_code == 0, uninstall.output
    # Services were confirmed listening before uninstall; all 14 ports must be
    # released. Agents share one process (samples.start_agents_server listens on
    # 8904/26335/26336; 8080 is only scanned by uninstall.sh), so they die
    # together — assert each port.
    for port in UNINSTALL_PORTS:
        assert wait_until(lambda p=port: not port_listening(p), timeout=60), (
            f"port {port} still listening after uninstall"
        )
    assert not pathlib.Path("/etc/nginx/conf.d/openan.conf").exists()
    # The default uninstall keeps the certificates of the public entry as PKI:
    # a re-installation reuses them and --purge is what removes them. The
    # uninstall reports this in its summary.
    assert "/etc/nginx/ssl/ certificates" in uninstall.output and "[KEEP]" in uninstall.output, (
        "the uninstall did not report the kept certificates:\n" + uninstall.output[-1500:]
    )
    ssl_dir = pathlib.Path("/etc/nginx/ssl")
    assert (ssl_dir / "cert.pem").is_file() and (ssl_dir / "key.pem").is_file(), (
        f"the certificates of the public entry were not kept under {ssl_dir}"
    )
    assert not component_has_runtime_files(cfg, "registry-center")
    assert not component_has_runtime_files(cfg, "orchestration-center")
    for name, argument, fallbacks in TOOL_COMMANDS:
        result = run([_resolve_tool(name, *fallbacks), argument], timeout=60)
        assert result.exit_code == 0, f"environment tool {name} is not preserved: {result.output}"


@getattr(pytest.mark, "DFX-openan-installation-serviceability-004")
@getattr(pytest.mark, "26-winter")
@pytest.mark.P2
@pytest.mark.full
def test_interactive_uninstall_shows_plan_and_cancels_without_changes(require_profile, cleanup):
    require_profile("online-vm")
    cfg = install_config()
    _install_full_stack(cfg)
    cancel = run_interactive(
        "./uninstall.sh",
        cwd=cfg.binary_dir,
        answers=[(r"Proceed with uninstallation\? \[y/N\]: ", "n")],
        evidence_stem="serviceability-004",
    )
    assert cancel.exit_code == 0, cancel.output
    # The plan lists the processes to kill, the units to disable and what the
    # uninstall preserves; nginx is only cleaned because it keeps serving the
    # other sites of the host.
    for section in ("OpenAN Uninstallation Plan", "Processes to kill:", "kill PID", "Systemd units to disable/stop:",
                    "Nginx to clean:", "Project directories:", "will be PRESERVED"):
        assert section in cancel.output, f"{section!r} missing from the uninstall plan:\n{cancel.output[-2000:]}"
    assert "[CANCEL] Uninstallation aborted." in cancel.output, cancel.output[-2000:]
    wait_registry_up()
    wait_orchestration_up()
    assert http_status("https://127.0.0.1/") == "200", "nginx entry stopped after the cancelled uninstall"
    assert pathlib.Path("/etc/nginx/conf.d/openan.conf").is_file(), "nginx config removed after the cancelled uninstall"
    assert (cfg.binary_dir / "registry-center").is_dir(), "project directory removed after the cancelled uninstall"
    uninstall = uninstall_binary(cfg)
    assert uninstall.exit_code == 0, uninstall.output
