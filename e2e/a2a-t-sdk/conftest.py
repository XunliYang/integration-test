from __future__ import annotations

import logging
import os
import socket
import sys
import time
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent

# The harness package is `a2at` under support/ (the openan-installation package owns the name `utils`).
if str(HERE / "support") not in sys.path:
    sys.path.insert(0, str(HERE / "support"))

from a2at.env import load_env  # noqa: E402

load_env()  # the harness reads the environment at import, so e2e/.env comes first

if os.environ.get("A2AT_STACK_MODE", "process") == "process":
    # Process mode needs no published ports: unless the variables name them, the stub LLM and the agents take free
    # ports for this session, so a stale process of an interrupted session cannot block the run.
    for _variable in ("A2AT_MOCK_LLM_PORT", "A2AT_AGENT_PORT_BASE"):
        if _variable not in os.environ:
            with socket.socket() as _sock:
                _sock.bind(("127.0.0.1", 0))
                os.environ[_variable] = str(_sock.getsockname()[1])

import a2at.config as harness_config  # noqa: E402
from a2at import bootstrap  # noqa: E402
from a2at.bootstrap import BootstrapError  # noqa: E402
from a2at.stack import Stack, StackError, StubLlm, compose_prefix, remove_tree, run  # noqa: E402

if Path(harness_config.__file__).resolve().parent != HERE / "support" / "a2at":
    raise ImportError("another copy of the a2at harness package is already imported; run one feature directory per pytest invocation")

LOG_DIR = harness_config.EVIDENCE_DIR
LOG_FILE = LOG_DIR / "test-run.log"
SCENES_DIR = LOG_DIR / "scenes"

CASE_IDS = (
    "FIT-a2a-t-sdk-negotiation-001", "FIT-a2a-t-sdk-negotiation-002", "FIT-a2a-t-sdk-negotiation-003", "FIT-a2a-t-sdk-negotiation-004",
    "FIT-a2a-t-sdk-negotiation-005", "FIT-a2a-t-sdk-negotiation-006", "FIT-a2a-t-sdk-negotiation-007", "FIT-a2a-t-sdk-negotiation-008",
    "FIT-a2a-t-sdk-negotiation-009", "FIT-a2a-t-sdk-negotiation-010", "FIT-a2a-t-sdk-negotiation-011", "FIT-a2a-t-sdk-negotiation-012",
    "FIT-a2a-t-sdk-negotiation-013",
    "FIT-a2a-t-sdk-authorization-001", "FIT-a2a-t-sdk-authorization-002", "FIT-a2a-t-sdk-authorization-003", "FIT-a2a-t-sdk-authorization-004",
    "FIT-a2a-t-sdk-authorization-005", "FIT-a2a-t-sdk-authorization-006",
    "FIT-a2a-t-sdk-task-template-001", "FIT-a2a-t-sdk-task-template-002", "FIT-a2a-t-sdk-task-template-003", "FIT-a2a-t-sdk-task-template-004",
    "FIT-a2a-t-sdk-task-template-005", "FIT-a2a-t-sdk-task-template-006", "FIT-a2a-t-sdk-task-template-007",
    "FIT-a2a-t-sdk-notification-001", "FIT-a2a-t-sdk-notification-002", "FIT-a2a-t-sdk-notification-003",
    "FIT-a2a-t-sdk-sample-001", "FIT-a2a-t-sdk-sample-002", "FIT-a2a-t-sdk-sample-003", "FIT-a2a-t-sdk-sample-004",
    "DFX-a2a-t-sdk-compatibility-001", "DFX-a2a-t-sdk-compatibility-002", "DFX-a2a-t-sdk-compatibility-003", "DFX-a2a-t-sdk-compatibility-004",
    "DFX-a2a-t-sdk-compatibility-005",
    "DFX-a2a-t-sdk-security-001", "DFX-a2a-t-sdk-security-002", "DFX-a2a-t-sdk-security-003",
    "DFX-a2a-t-sdk-reliability-001", "DFX-a2a-t-sdk-reliability-002", "DFX-a2a-t-sdk-reliability-003", "DFX-a2a-t-sdk-reliability-004",
    "DFX-a2a-t-sdk-diagnosability-001", "DFX-a2a-t-sdk-diagnosability-002",
    "DFX-a2a-t-sdk-testability-001", "DFX-a2a-t-sdk-testability-002",
    "DFX-a2a-t-sdk-performance-001",
)

MARKER_NAMES = ["a2a-t-sdk", "26-winter", "P0", "P1", "P2", "smoke", "full", "slow", "python", "java", *CASE_IDS]

#: The Java reference agent is delivered with batch C; its Maven module marks the point from which the java stack runs.
JAVA_READY = (HERE / "support" / "java" / "pom.xml").is_file()
#: Compose images batch A needs; later batches extend the list when their services land.
COMPOSE_IMAGES = ("mock-llm", "a2at-harness", "a2at-agent-python", "sample-py-server")


def _setup_logging():
    """A file handler per session: the console copy comes from pytest's live log (``--log-cli-level`` in pytest.ini)."""
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("a2at-e2e")
    logger.setLevel(logging.INFO)
    logger.propagate = False
    if not logger.handlers:  # a second import of this module must not duplicate the handler
        fh = logging.FileHandler(LOG_FILE, mode="a", encoding="utf-8")
        fh.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s", datefmt="%H:%M:%S"))
        logger.addHandler(fh)
    return logger


log = _setup_logging()


def pytest_configure(config):
    for name in MARKER_NAMES:
        config.addinivalue_line("markers", f"{name}: a2a-t-sdk test package label")


# ---- progress + detailed log into test-run.log --------------------------------------

_session_start = None
_collected_items = []
_total_items = 0
_outcomes = {"passed": 0, "failed": 0, "errored": 0, "skipped": 0}
_dirty_cleanups = []


def pytest_sessionstart(session):
    global _session_start
    _session_start = time.time()
    log.info("=" * 60)
    log.info("TEST SESSION START mode=%s evidence=%s", harness_config.STACK_MODE, LOG_DIR)
    _collected_items.clear()


def pytest_collection_finish(session):
    global _total_items
    _total_items = len(session.items)
    _collected_items.extend(session.items)
    log.info("collected %d items", _total_items)


@pytest.hookimpl(tryfirst=True)
def pytest_runtest_setup(item):
    idx = _collected_items.index(item) + 1 if item in _collected_items else 0
    pct = (idx / _total_items * 100) if _total_items else 0
    log.info("[%3d%%] START %s", pct, item.nodeid)


@pytest.hookimpl(trylast=True)
def pytest_runtest_teardown(item):
    log.info("END   %s", item.nodeid)


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    report = outcome.get_result()
    setattr(item, f"rep_{report.when}", report)


@pytest.hookimpl(tryfirst=True)
def pytest_runtest_logreport(report):
    if report.when == "call":
        outcome = "passed" if report.passed else "failed" if report.failed else "skipped"
        log.info("%s %s (%.1fs)", outcome.upper(), report.nodeid, report.duration)
    elif report.when == "setup" and report.skipped:
        outcome = "skipped"
        reason = report.longreprtext.splitlines()[-1] if hasattr(report, "longreprtext") else ""
        log.info("SKIPPED %s: %s", report.nodeid, reason[:160])
    elif report.when == "setup" and report.failed:
        outcome = "errored"
        log.info("ERROR %s at setup", report.nodeid)
    elif report.when == "teardown" and report.failed:
        log.error("ERROR %s at teardown", report.nodeid)
        return
    else:
        return
    _outcomes[outcome] += 1


def pytest_sessionfinish(session, exitstatus):
    elapsed = time.time() - _session_start if _session_start else 0
    log.info("TEST SESSION END  elapsed=%.1fs  collected=%d  passed=%d failed=%d errored=%d skipped=%d",
             elapsed, _total_items, _outcomes["passed"], _outcomes["failed"], _outcomes["errored"], _outcomes["skipped"])
    if _dirty_cleanups:
        log.error("HOST LEFT DIRTY BY FAILED CLEANUP: %s", "; ".join(_dirty_cleanups))


# ---- fixtures ------------------------------------------------------------------------

@pytest.fixture(scope="session", autouse=True)
def install_env():
    """Bring the prerequisites of the mode up for the whole session: process mode builds the SDK checkouts and the Python
    stack's virtual environment (cached under e2e/.a2at-cache), compose mode builds the images and starts the stub LLM."""
    if harness_config.STACK_MODE != "process":
        probe = run(["docker", "compose", "version"])
        if probe.code:
            pytest.fail(f"compose mode needs Docker Compose v2 on this host: {probe.output.strip()[-400:]}")
        log.info("building the images %s", ", ".join(COMPOSE_IMAGES))
        built = run([*compose_prefix(), "build", *COMPOSE_IMAGES], timeout=3600)
        if built.code:
            pytest.fail(f"cannot build the Compose images: {built.output[-4000:]}")
        started = run([*compose_prefix(), "up", "-d", "--wait", "mock-llm"], timeout=600)
        if started.code:
            pytest.fail(f"cannot start mock-llm: {started.output[-2000:]}")
        yield
        run([*compose_prefix(), "down", "--remove-orphans", "--timeout", "10"], timeout=300)
    else:
        started = time.monotonic()
        try:
            python = bootstrap.python_environment()
        except BootstrapError as error:
            pytest.fail(f"cannot prepare the Python stack (cache {bootstrap.CACHE_DIR}): {error}")
        # Every harness process of the session - stub LLM, agent, CLI, samples - runs on this interpreter.
        os.environ["A2AT_VENV_PYTHON"] = str(python)
        log.info("python stack ready in %.0fs: %s (cache %s)", time.monotonic() - started, python, bootstrap.CACHE_DIR)
        if JAVA_READY and harness_config.STACK_MODE == "process":
            try:
                log.info("java agent ready: %s", bootstrap.java_agent())
            except BootstrapError as error:
                _java_problems.extend(str(error).split("; "))
                log.warning("the Java stack cannot be built on this host, java items skip: %s", error)
        yield


#: Why the Java stack cannot run in this session (no JDK / Maven); empty when it can.
_java_problems: list[str] = []


@pytest.fixture(scope="session")
def shared_stub() -> StubLlm:
    """The stub LLM service shared by every case in compose mode."""
    return StubLlm("python")


def _case_id(node) -> str:
    return next((marker.name for marker in node.iter_markers() if marker.name.startswith(("FIT-", "DFX-"))), node.name)


@pytest.fixture
def stack(request, stack_name, install_env, shared_stub):
    """The stack under test of the case (``python`` or ``java``): a fresh, empty case directory the case starts with its scenario."""
    name = stack_name
    if name == "java":
        if not JAVA_READY:
            pytest.skip("the Java reference agent is delivered with batch C")
        if _java_problems:
            pytest.skip(f"the Java stack cannot be built on this host: {'; '.join(_java_problems)}")
    case_id = _case_id(request.node)
    case_dir = LOG_DIR / f"{case_id}-{name}"
    try:
        remove_tree(case_dir)
    except OSError as error:
        pytest.fail(f"cannot remove the case directory of a previous run {case_dir}: {error}")
    controller = Stack(name, case_dir, stub=shared_stub if harness_config.STACK_MODE != "process" else None)
    yield controller
    failed_run = any(report is not None and report.failed
                     for report in (getattr(request.node, "rep_setup", None), getattr(request.node, "rep_call", None)))
    if not controller.case_dir.exists() and not controller.commands:
        return
    if failed_run and controller.case_dir.exists():
        try:
            for path in controller.capture_scene(SCENES_DIR / f"{case_id}-{name}"):
                log.info("SCENE %s", path)
        except (OSError, StackError) as error:
            log.error("SCENE capture failed for %s: %s", case_id, error)
    leftovers = controller.clean()
    if leftovers:
        log.error("CLEANUP left behind for %s[%s]: %s", case_id, name, "; ".join(leftovers))
        _dirty_cleanups.append(f"{case_id}[{name}]")
