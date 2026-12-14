"""Fixtures and labels for the cross-component SIT package (e2e/system-integration).

Environment-provided stack: registry, Orchestration Center, its sample
agents, the mockagent gateway and the Mock LLM are started by the environment; this package
only connects. Session fixtures are read-only (config, login state, card look-ups); every
mutable thing a case creates (PSOP, card, Mock LLM rules, worker policy) is owned by a
function-scoped fixture and removed in teardown, with a failure-path sweeper.
"""
from __future__ import annotations

import json
import logging
import sys
import time
import uuid
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent

if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import utils.env as _utils_env  # noqa: E402

if Path(_utils_env.__file__).resolve().parent != HERE / "utils":
    raise ImportError(
        "another feature package's `utils` is already imported; run one feature directory per pytest invocation"
    )

from utils import psops  # noqa: E402
from utils.marks import MODULE_MARKS  # noqa: E402
from utils.a2at import A2atContent, cleanup_env  # noqa: E402
from utils.center import CenterClient, CenterLoginError  # noqa: E402
from utils.env import SitConfigError, load_env, sit_config  # noqa: E402
from utils.http import HttpError  # noqa: E402
from utils.mock_llm_client import MockLlmClient, MockLlmError  # noqa: E402
from utils.registry import RegistryClient, RegistryError  # noqa: E402

LOG_DIR = HERE.parent / "evidence" / "system-integration"
LOG_FILE = LOG_DIR / "test-run.log"

SLUGS = ("spn-line-diagnosis", "spn-line-full-process", "cross-domain-complaint", "complaint-handling",
         "intent-energy-saving")
COUNTS = {"spn-line-diagnosis": 9, "spn-line-full-process": 9, "cross-domain-complaint": 8,
          "complaint-handling": 7, "intent-energy-saving": 4}
CASE_IDS = tuple(f"SIT-{slug}-{n:03d}" for slug in SLUGS for n in range(1, COUNTS[slug] + 1))
REAL_LLM_CASE_IDS = ("SIT-spn-line-diagnosis-009", "SIT-spn-line-full-process-009", "SIT-cross-domain-complaint-008")

MARKER_NAMES = [
    *MODULE_MARKS,
    "orchestration-center", "registry-center", "workflow-exec-engine", "a2a-t-sdk", "mockagent",
    "P0", "P1", "P2", "smoke", "full", "slow", "llm_real",
    *CASE_IDS,
]


def _setup_logging():
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("openan-e2e-sit")
    logger.setLevel(logging.INFO)
    logger.propagate = False
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(message)s", datefmt="%H:%M:%S")
    fh = logging.FileHandler(LOG_FILE, mode="a", encoding="utf-8")
    fh.setFormatter(fmt)
    sh = logging.StreamHandler(sys.stderr)
    sh.setFormatter(fmt)
    logger.addHandler(fh)
    logger.addHandler(sh)
    return logger


log = _setup_logging()


def pytest_configure(config):
    for name in MARKER_NAMES:
        config.addinivalue_line("markers", f"{name}: system-integration test package label")


# ---- LLM-mode selection ------------------------------------------------------

_session_start = None
_collected_items = []
_total_items = 0
_outcomes = {"passed": 0, "failed": 0, "errored": 0, "skipped": 0}
_dirty_cleanups: list[str] = []


def pytest_sessionstart(session):
    global _session_start
    _session_start = time.time()
    log.info("=" * 60)
    log.info("TEST SESSION START (system-integration)")
    _collected_items.clear()


def pytest_collection_finish(session):
    global _total_items
    _total_items = len(session.items)
    _collected_items.extend(session.items)
    log.info("collected %d items", _total_items)


def pytest_collection_modifyitems(config, items):
    """Select the executable set by SIT_LLM_MODE: ``mock`` deselects llm=real cases, ``real`` the others."""
    load_env()
    mode = sit_config().llm_mode if _configured() else "mock"
    skip_real = pytest.mark.skip(reason="llm=real variant: not selected because SIT_LLM_MODE=mock")
    skip_mock = pytest.mark.skip(reason="Mock LLM case: not selected because SIT_LLM_MODE=real")
    deselected = []
    for item in items:
        is_real = bool(item.get_closest_marker("llm_real"))
        if is_real and mode != "real":
            item.add_marker(skip_real)
            deselected.append(item)
        elif not is_real and mode == "real":
            item.add_marker(skip_mock)
            deselected.append(item)
    if deselected:
        log.info("not selected by SIT_LLM_MODE=%s: %d case(s)", mode, len(deselected))


def _configured() -> bool:
    try:
        sit_config()
        return True
    except SitConfigError:
        return False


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
        log.info("SKIPPED %s: %s", report.nodeid, str(report.longrepr)[-160:])
    elif report.when == "setup" and report.failed:
        outcome = "errored"
        log.info("ERROR %s at setup", report.nodeid)
    elif report.when == "teardown" and report.failed:
        log.error("ERROR %s at teardown", report.nodeid)
        return
    else:
        return
    _outcomes[outcome] += 1


def pytest_sessionfinish(session):
    elapsed = time.time() - _session_start if _session_start else 0
    log.info(
        "TEST SESSION END  elapsed=%.1fs  collected=%d  passed=%d failed=%d errored=%d skipped=%d",
        elapsed, _total_items,
        _outcomes["passed"], _outcomes["failed"], _outcomes["errored"], _outcomes["skipped"],
    )
    if _dirty_cleanups:
        log.error("ENVIRONMENT LEFT DIRTY BY FAILED CLEANUP: %s", "; ".join(_dirty_cleanups))


# ---- session fixtures (read-only) ----------------------------------------------


@pytest.fixture(scope="session", autouse=True)
def sit_env():
    """Load e2e/.env and expose the typed SIT config; skip when not configured."""
    load_env()
    try:
        cfg = sit_config()
    except SitConfigError as exc:
        pytest.skip(f"{exc} (copy e2e/.env.template to e2e/.env and fill it in)")
    log.info("center=%s registry=%s mock_llm=%s llm_mode=%s gateway=%s",
             cfg.center_url, cfg.registry_url, cfg.mock_llm_url or "<unset>", cfg.llm_mode,
             cfg.mockagent_gateway_url or "<unset>")
    return cfg


@pytest.fixture(scope="session")
def run_id() -> str:
    """Per-run suffix for every test-owned name and Intent marker."""
    return uuid.uuid4().hex[:8]


@pytest.fixture(scope="session")
def center(sit_env) -> CenterClient:
    """A logged-in Orchestration Center client (session + API Bearer tokens; never mutates state)."""
    if not sit_env.access_password:
        pytest.skip("ORCH_ACCESS_PASSWORD is not set (admin login needs it)")
    client = CenterClient(sit_env.center_url)
    try:
        summary = client.login("admin", sit_env.access_password)
    except (CenterLoginError, HttpError) as exc:
        pytest.skip(f"orchestration-center login unavailable: {exc}")
    log.info("center login ok (auth_required=%s)", summary.get("auth_required"))
    return client


@pytest.fixture(scope="session")
def registry(sit_env) -> RegistryClient:
    """A Registry Center client (the bearer token is optional: the lab stack runs the registry in HTTP mode)."""
    client = RegistryClient(sit_env.registry_url, sit_env.registry_token or None, verify_tls=sit_env.registry_verify_tls)
    try:
        cards = client.cards()
    except (RegistryError, HttpError) as exc:
        pytest.skip(f"registry-center unavailable: {exc}")
    log.info("registry ok (%d cards, token=%s)", len(cards), "yes" if sit_env.registry_token else "none")
    return client


@pytest.fixture(scope="session")
def mock_llm(sit_env) -> MockLlmClient | None:
    """The Mock LLM control client; skips Mock LLM cases when it is not reachable."""
    if not sit_env.mock_llm_url:
        pytest.skip("MOCK_LLM_URL is not set (Mock LLM cases need the test-owned Mock LLM)")
    client = MockLlmClient(sit_env.mock_llm_url)
    try:
        client.health()
    except MockLlmError as exc:
        pytest.skip(f"Mock LLM unavailable: {exc}")
    return client


@pytest.fixture(scope="session")
def host_card(registry) -> dict:
    return registry.card(psops.HOST_AGENT)


@pytest.fixture(scope="session")
def city1_card(registry) -> dict:
    return registry.card(psops.CITY1)


@pytest.fixture(scope="session")
def city2_card(registry) -> dict:
    return registry.card(psops.CITY2)


@pytest.fixture(scope="session")
def a2at(sit_env) -> A2atContent:
    """A2A-T content builder whose SDK talks to the Mock LLM."""
    builder = A2atContent(sit_env.mock_llm_url)
    yield builder
    cleanup_env(builder)


# ---- function fixtures (mutable state per case) ---------------------------------


class CleanupPlan:
    """LIFO best-effort steps for the failure path of one case."""

    def __init__(self) -> None:
        self._steps: list[tuple[str, callable]] = []

    def add(self, label: str, step, *args, **kwargs) -> None:
        self._steps.append((label, lambda: step(*args, **kwargs)))

    def run(self) -> list[str]:
        dirty = []
        for label, step in reversed(self._steps):
            try:
                step()
            except Exception as exc:  # noqa: BLE001 - keep cleaning the rest
                dirty.append(f"{label} ({type(exc).__name__}: {exc})")
        return dirty


@pytest.fixture
def cleanup(request):
    """Failure-path sweeper: a passing case has asserted its own cleanup step."""
    plan = CleanupPlan()
    yield plan
    # an xfail (open component defect) stops the case before its own cleanup step, exactly like a
    # failure does, so it is swept as well
    failed = any(
        report is not None and (report.failed or getattr(report, "wasxfail", None) is not None)
        for report in (getattr(request.node, "rep_setup", None), getattr(request.node, "rep_call", None))
    )
    if not failed:
        return
    dirty = plan.run()
    log.error("failure cleanup for %s: %s", request.node.name, dirty or "ok")
    _dirty_cleanups.extend(f"{request.node.name}: {label}" for label in dirty)


@pytest.fixture
def evidence(request, sit_env):
    """Collect named artefacts and write them to EVIDENCE_DIR when the case fails."""
    artefacts: dict[str, object] = {}

    def add(name: str, payload) -> None:
        artefacts[name] = payload

    yield add
    failed = any(
        report is not None and report.failed
        for report in (getattr(request.node, "rep_setup", None), getattr(request.node, "rep_call", None))
    )
    if not failed or not artefacts:
        return
    case_dir = sit_env.evidence_dir / request.node.name.replace("[", "_").replace("]", "_").replace("/", "_")
    case_dir.mkdir(parents=True, exist_ok=True)
    for name, payload in artefacts.items():
        text = payload if isinstance(payload, str) else json.dumps(payload, ensure_ascii=False, indent=2, default=str)
        (case_dir / f"{name}.json").write_text(text, encoding="utf-8")
    log.info("evidence written to %s", case_dir)


class PsopFactory:
    """Create test-owned PSOPs; every id is deleted in teardown (re-query must be 404)."""

    def __init__(self, center: CenterClient, plan: CleanupPlan):
        self.center = center
        self.ids: list[str] = []
        self.plan = plan
        plan.add("delete PSOPs", self.delete_all)

    def create(self, psop: dict) -> str:
        workflow_id = self.center.create_workflow(psop)
        self.ids.append(workflow_id)
        log.info("created PSOP %s (%s)", workflow_id, psop.get("name"))
        return workflow_id

    def delete_all(self) -> None:
        for workflow_id in list(self.ids):
            self.center.delete_workflow(workflow_id)
        self.ids.clear()

    def assert_deleted(self) -> None:
        for workflow_id in list(self.ids):
            res = self.center.get_workflow(workflow_id)
            assert res.status == 404, f"PSOP {workflow_id} still exists: HTTP {res.status}"
        self.ids.clear()


@pytest.fixture
def psop_factory(center, cleanup) -> PsopFactory:
    return PsopFactory(center, cleanup)


class CardFactory:
    """Register test-owned cards; every card is deregistered in teardown."""

    def __init__(self, registry: RegistryClient, plan: CleanupPlan):
        self.registry = registry
        self.cards: list[tuple[str, str]] = []
        self.plan = plan
        plan.add("deregister cards", self.delete_all)

    def register(self, card: dict) -> tuple[str, str]:
        res = self.registry.register_cards([card])
        assert res.status in (200, 201), f"register {card.get('name')}: HTTP {res.status} {res.body[:200]}"
        identity = self.registry.card_identity(card)
        self.cards.append(identity)
        log.info("registered card %s/%s", *identity)
        return identity

    def delete_all(self) -> None:
        for organization, name in list(self.cards):
            self.registry.delete_card(organization, name)
        self.cards.clear()

    def assert_deleted(self) -> None:
        for organization, name in list(self.cards):
            self.registry.assert_card_gone(organization, name)
        self.cards.clear()


@pytest.fixture
def card_factory(registry, cleanup) -> CardFactory:
    return CardFactory(registry, cleanup)


@pytest.fixture
def mock_rules(mock_llm, cleanup):
    """Install Mock LLM rules for one case; teardown clears rules and captures and asserts both empty."""
    from utils import rules as rules_mod

    def install(payload: dict) -> None:
        mock_llm.clear_requests()
        mock_llm.set_rules(payload)

    cleanup.add("clear Mock LLM rules", mock_llm.clear_rules)
    cleanup.add("clear Mock LLM captures", mock_llm.clear_requests)
    install(rules_mod.rules())
    yield install
    mock_llm.clear_rules()
    mock_llm.clear_requests()
    mock_llm.assert_rules_empty()
    mock_llm.assert_requests_empty()


def unreachable_card(template: dict, name: str, url: str) -> dict:
    card = dict(template)
    card["name"] = name
    card["supportedInterfaces"] = [{"protocolBinding": "HTTP+JSON", "protocolVersion": "1.0.0", "url": url}]
    return card


@pytest.fixture(scope="session")
def unreachable_card_template() -> dict:
    with (psops.FIXTURES / "mockagent_agents" / "unreachable_card.json").open(encoding="utf-8") as handle:
        return json.load(handle)
