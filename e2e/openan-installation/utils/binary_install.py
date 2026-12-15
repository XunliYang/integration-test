from __future__ import annotations

import logging

from utils.env import InstallConfig, InstallConfigError, install_config
from utils.oc_auth import get_admin_token
from utils.shell import (
    CommandResult,
    curl_request,
    http_status,
    port_listening,
    register_secret,
    run,
    run_interactive,
    save_evidence,
    wait_until,
)

log = logging.getLogger("openan-e2e.binary")

# The binary registry-center has no /health route; its FastAPI app only exposes
# /rest/v1/registry-center/* (openapi/docs disabled). The query endpoint returns
# 200 with an empty list when the service is up and reachable.
REGISTRY_BASE = "http://127.0.0.1:5000"
REGISTRY_UP = f"{REGISTRY_BASE}/rest/v1/registry-center/agent-cards"
ORCHESTRATION_UP = "https://127.0.0.1/api/orchestrate/rest/v1/orchestrate/templates"


def keep_sample_server_state(evidence_stem: str, install_output: str) -> None:
    """Record the sample agents server as it is right after an install.

    The server is started by install.sh with nohup; when it stops before any
    of its servers listens, the installer only reports that fact. Its process
    state and its log are kept as evidence so that the cause can be read back
    after the uninstall removed the directory.
    """
    cfg = install_config()
    log_file = cfg.binary_dir / "orchestration-center" / "agents-server.log"
    verdict = "running" if "agents examples server:" in install_output else "not started"
    lines = [
        f"installer verdict: {verdict}",
        f"processes: {run(['pgrep', '-af', 'samples.start_agents_server']).stdout.strip() or 'NONE'}",
        f"ports listening: {sorted(port for port in SAMPLE_AGENTS_PORTS if port_listening(port))}",
        f"agents-server.log: {log_file.stat().st_size if log_file.is_file() else 'MISSING'} bytes",
    ]
    if log_file.is_file():
        lines.append("--- agents-server.log ---")
        lines.append(log_file.read_text(encoding="utf-8", errors="replace"))
    save_evidence(f"{evidence_stem}-sample-state", "\n".join(lines) + "\n")


def registry_token(cfg: InstallConfig | None = None) -> str:
    """Return the Bearer token of the installed registry-center, or an empty string.

    The installer enables static Bearer authentication on registry-center and
    keeps the token as REGISTRY_ACCESS_TOKEN in its config.env. The value is
    registered as a secret so that it never reaches evidence files or reports.
    """
    config = ((cfg or install_config()).binary_dir / "config.env")
    try:
        for line in config.read_text(encoding="utf-8").splitlines():
            key, _, value = line.partition("=")
            if key.strip() == "REGISTRY_ACCESS_TOKEN" and value.strip():
                # config.env may quote the value; the token is the text inside.
                token = value.strip().strip("\"'")
                register_secret(token)
                return token
    except OSError:
        pass
    return ""


def registry_auth_headers(cfg: InstallConfig | None = None) -> list[str]:
    # The token itself is sent: registry-center compares its digest with the
    # credential file. redact() masks the registered value before any output
    # is written, so it still never reaches evidence files or reports.
    token = registry_token(cfg)
    return [f"Authorization: Bearer {token}"] if token else []


def registry_get_status(url: str, timeout: int = 30) -> str:
    """Status of a GET on a registry-center endpoint, sent with the Bearer token."""
    return curl_request("GET", url, headers=registry_auth_headers(), timeout=timeout)[1]


def component_has_runtime_files(cfg: InstallConfig, component: str) -> bool:
    """Tell whether a component directory still holds files other than kept state.

    Without --purge the uninstaller removes the program files of a component and
    keeps its etc/, data/ and log/ directories, so the directory itself remains
    on disk after a successful uninstall.
    """
    component_dir = cfg.binary_dir / component
    if not component_dir.exists():
        return False
    return any(entry.name not in {"etc", "data", "log"} for entry in component_dir.iterdir())

# orchestration-center v1.0.2 samples.start_agents_server starts a local server
# only for the agent cards that define an executor class: the Host Agent and
# the two SPN Domain Agents (8904, 26335, 26336). The remaining sample cards are
# registered in registry-center only and open no local port. uninstall.sh also
# scans 8080.
SAMPLE_AGENTS_PORTS = (8904, 26335, 26336)

UNINSTALL_PORTS = (5000, 5001, 8080, *SAMPLE_AGENTS_PORTS)

DEFAULT_ANSWERS = [
    (r"Skip LLM configuration and configure manually\?", "y"),
    (r"Start sample agents server\?", "n"),
]

SAMPLE_ANSWERS = [
    (r"Skip LLM configuration and configure manually\?", "y"),
    (r"Start sample agents server\?", "y"),
]


def binary_answers(*, registry_url: str | None = None, start_sample: bool = False) -> list:
    answers = list(SAMPLE_ANSWERS if start_sample else DEFAULT_ANSWERS)
    if registry_url:
        answers.insert(1, (r"Enter registry center URL \[", registry_url))
    return answers


def llm_answers(cfg: InstallConfig, *, start_sample: bool = False, both_projects: bool = False) -> list:
    """Answers for an install that configures the LLM instead of skipping it.

    The sample agents call the chat model, so the examples server only starts
    when the private runtime env already carries an API key when the install
    reaches it. The installer delegates the LLM configuration to
    configure_llm.sh, which asks for the model, the API URL and the API key.
    The key is typed at the prompt, never passed on a command line.
    """
    if not (cfg.llm_model and cfg.llm_api_url and cfg.llm_api_key):
        raise InstallConfigError("OPENAN_INSTALL_LLM_MODEL / _API_URL / _API_KEY are required to configure the LLM")
    register_secret(cfg.llm_api_key)
    # The installer asks for the sample agents server before the LLM step.
    answers = []
    if start_sample:
        answers.append((r"Start sample agents server\?", "y"))
    answers += [
        (r"Skip LLM configuration and configure manually\?", "n"),
        (r"Enter LLM model name", cfg.llm_model),
        (r"Enter LLM API URL", cfg.llm_api_url),
        (r"Enter (?:your API key|API key \[\*\*\*\])", cfg.llm_api_key),
    ]
    if both_projects:
        answers.append((r"Use same LLM config for orchestration\?", "y"))
    return answers


def wait_registry_up(timeout: int = 120) -> None:
    # The install script backgrounds uvicorn and exits before it is listening;
    # poll until the query endpoint answers 200. The endpoint requires the
    # Bearer token that the installer generated, otherwise it answers 401.
    assert wait_until(lambda: registry_get_status(REGISTRY_UP) == "200", timeout=timeout), REGISTRY_UP


def _private_env_value(cfg: InstallConfig, component: str, key: str) -> str:
    """Return one value of a component's private runtime env file, or "".

    install.sh renders etc/conf/openan-runtime.env with the credentials a
    service needs (OC_ADMIN_INITIAL_PASSWORD, REGISTRY_ACCESS_TOKEN, ...). The
    file is only readable by root and is never copied into evidence.
    """
    env_file = cfg.binary_dir / component / "etc" / "conf" / "openan-runtime.env"
    try:
        for line in env_file.read_text(encoding="utf-8").splitlines():
            name, _, value = line.partition("=")
            if name.strip() == key:
                return value.strip().strip("\"'")
    except OSError:
        pass
    return ""


def orchestration_headers(cfg: InstallConfig | None = None) -> dict[str, str]:
    """Return the Authorization header of an orchestration-center admin session.

    The installer runs orchestration-center with user authentication, so its
    REST API answers 401 to a request without a token. The admin token is
    obtained with the initial password that install.sh generated for the admin
    account. The password and the token are registered as secrets.
    """
    cfg = cfg or install_config()
    password = _private_env_value(cfg, "orchestration-center", "OC_ADMIN_INITIAL_PASSWORD")
    if not password:
        raise InstallConfigError("OC_ADMIN_INITIAL_PASSWORD is missing from the orchestration-center runtime env")
    token = get_admin_token("https://127.0.0.1", password, evidence_stem="binary-oc-login")
    if token.status != "200":
        # Only the status is reported: the body may carry credential material,
        # and it is not JSON at all while nginx answers for a backend that is
        # not up yet (502).
        raise AssertionError(
            f"orchestration-center admin login answered {token.status}, expected 200 with an access token"
        )
    body = token.payload
    access_token = body.get("access_token", "") if isinstance(body, dict) else ""
    if not access_token:
        raise AssertionError("orchestration-center admin login answered 200 without an access token")
    register_secret(access_token)
    return {"Authorization": f"Bearer {access_token}"}


def wait_orchestration_up(timeout: int = 120) -> None:
    # The API is polled without a token until the backend answers 401: that is
    # the answer of a running backend to a request without credentials, while
    # nginx answers 502 for a backend that is still starting. This poll does
    # not touch the authentication API. The login is then made once: a token
    # request that is repeated on every poll exceeds the request limit of the
    # authentication API and the login is then refused with 429.
    assert wait_until(lambda: http_status(ORCHESTRATION_UP) == "401", timeout=timeout, interval=5), (
        f"{ORCHESTRATION_UP} did not answer 401 to a request without a token within {timeout}s"
    )
    headers = orchestration_headers()
    assert wait_until(lambda: http_status(ORCHESTRATION_UP, headers=headers) == "200", timeout=timeout, interval=5), (
        f"{ORCHESTRATION_UP} did not answer 200 with an admin token within {timeout}s"
    )


RUNTIME_PROBE = (
    'for c in python3.12 python3; do command -v "$c" >/dev/null 2>&1 && echo "python $c $("$c" --version 2>&1)"; done;'
    ' command -v node >/dev/null 2>&1 && echo "node $(node --version 2>&1)"; true'
)


def _meets(version: str, major: int, minor: int, *, exact_major: bool = False) -> bool:
    parts = version.split(".")
    try:
        found = (int(parts[0]), int(parts[1]))
    except (IndexError, ValueError):
        return False
    if exact_major:
        return found[0] == major and found[1] >= minor
    return found >= (major, minor)


def parse_host_runtimes(probe_output: str) -> dict:
    runtimes = {"python": None, "node": None}
    for line in probe_output.splitlines():
        name, _, rest = line.partition(" ")
        if name == "python" and runtimes["python"] is None:
            command, _, raw = rest.partition(" ")
            fields = raw.split()
            if len(fields) > 1 and _meets(fields[1], 3, 12, exact_major=True):
                runtimes["python"] = (command, fields[1])
        elif name == "node" and runtimes["node"] is None:
            version = rest.replace("v", "", 1)
            if _meets(version, 20, 19):
                runtimes["node"] = version
    return runtimes


def host_runtimes() -> dict:
    """Runtimes install.sh reuses instead of installing: {"python": (command, version) | None, "node": version | None}."""
    runtimes = parse_host_runtimes(run(RUNTIME_PROBE, timeout=60).stdout)
    python = runtimes["python"]
    log.info("host runtimes before install: python=%s node=%s", f"{python[1]} ({python[0]})" if python else "none", runtimes["node"] or "none")
    return runtimes


def run_binary_script(
    cfg: InstallConfig,
    script: str,
    *arguments: str,
    answers: list | None = None,
    evidence_stem: str | None = None,
) -> CommandResult:
    command = " ".join((f"./{script}", *arguments))
    return run_interactive(
        command,
        cwd=cfg.binary_dir,
        answers=answers or [],
        evidence_stem=evidence_stem,
    )


def install_binary(
    cfg: InstallConfig,
    *flags: str,
    answers: list | None = None,
    evidence_stem: str | None = None,
) -> CommandResult:
    return run_binary_script(
        cfg,
        "install.sh",
        *flags,
        answers=DEFAULT_ANSWERS if answers is None else answers,
        evidence_stem=evidence_stem,
    )


EXTERNAL_RUNTIME_TABLES = {
    # database -> user -> tables whose rows a previous case left behind
    "orchestration_center": ("orchestration", ("users",)),
    "registry_center": ("registry", ("agent_card", "registry_events")),
}


def clear_external_runtime_data(cfg: InstallConfig | None = None) -> None:
    """Remove the data that a previous case left in the external database.

    uninstall.sh never touches an external database, so two kinds of rows
    survive an uninstall. orchestration-center creates the initial 'admin' only
    when its user table is empty; an account that is left behind keeps its
    changed password and the initial password of config.env no longer opens a
    session. The agent registrations and the registry event log are written by
    the sample agents server while a case runs, not by the installer. Both
    would carry the state of one case into the next one.

    Each table is emptied in its own transaction, so a table that cannot be
    emptied (for example because of a referential constraint) does not stop
    the others. The workflow data (psop) and the execution records are
    installed by the installer and are left as they are.
    """
    cfg = cfg or install_config()
    if not (cfg.external_db_type and cfg.external_db_host and cfg.external_db_port and cfg.external_db_password):
        return
    if cfg.external_db_type != "postgresql":
        raise InstallConfigError(f"clearing the external runtime data is not implemented for {cfg.external_db_type}")
    import psycopg2

    for database, (user, tables) in EXTERNAL_RUNTIME_TABLES.items():
        connection = psycopg2.connect(
            host=cfg.external_db_host, port=int(cfg.external_db_port), dbname=database,
            user=user, password=cfg.external_db_password, connect_timeout=30,
        )
        try:
            for table in tables:
                with connection, connection.cursor() as cursor:
                    cursor.execute(f"DELETE FROM {table}")
                    log.info("external runtime data removed: %s.%s %s row(s)", database, table, cursor.rowcount)
        finally:
            connection.close()


def uninstall_binary(cfg: InstallConfig) -> CommandResult:
    """Remove the binary installation and leave the host ready for the next case.

    The default level of uninstall.sh is used on purpose. It removes the
    application and keeps the data, the certificates, the configuration and
    the local toolchains: a purge would also remove config.env and the
    directory of a bundled database, which makes the next installation start
    from a state that this host cannot reach. What would otherwise carry the
    state of this case into the next one is removed here instead: the admin
    accounts, the agent registrations and the registry event log in the
    external database.

    The external data is cleared even when uninstall.sh fails: a case that
    fails must not make the next one fail for a reason of its own.
    """
    result = run("./uninstall.sh --force", cwd=cfg.binary_dir, timeout=600)
    try:
        clear_external_runtime_data(cfg)
    except Exception as error:  # noqa: BLE001 - reported with the uninstall result
        if result.exit_code == 0:
            raise
        log.error("clearing the external runtime data failed after a failed uninstall: %s", error)
    return result


def configure_llm_interactive(cfg: InstallConfig, model: str, url: str, api_key: str, *targets: str) -> CommandResult:
    answers = [
        (r"Enter LLM model name", model),
        (r"Enter LLM API URL", url),
        (r"Enter (?:your API key|API key \[\*\*\*\])", api_key),
    ]
    return run_binary_script(cfg, "configure_llm.sh", *(targets or ("--reg",)), answers=answers)
