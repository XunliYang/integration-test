"""FIT-registry-center-mgmt-frontend-001..007: the management app in a browser.

The app is the repository's own registry-center-web production bundle, served
behind the same-origin proxy its README documents. Every case drives a fresh
browser context against its own registry instance and asserts through the UI
(text and element state), cross-checking the backend through the REST API.
The UI language is forced to English so the labels match the en locale.
"""
import re
import socket
import threading
import time

from conftest import ORG, card

CARDS = "/rest/v1/registry-center/agent-cards"
MANAGE = f"{CARDS}/manage"
REVIEW = f"{CARDS}/{{org}}/{{name}}/review-status"
SETTINGS_BTN = "Settings"           # header button title
VIEW_REGISTRY = "Agent Registry"
VIEW_HEARTBEAT = "Heartbeat Monitor"


def _web_registry(factory, name, **kw):
    # The app authenticates with a client certificate and sends no bearer
    # token, so the registry must not run in token identity mode.
    return factory(name, identity_mode="certificate", **kw)


def _seed(reg, *names, layer=None, org=ORG, publish=()):
    for n in names:
        reg.post(CARDS, json={"agentCards": [{"agentCard": card(n, org), "layer": layer} if layer else card(n, org)]}, expect=201)
    for n in publish:
        reg.post(f"{CARDS}/{org}/{n}/publish", json={"remark": "seed"}, expect=200)


def _manage_names(reg):
    return sorted(a["name"] for a in reg.get(MANAGE, expect=200).json()["agentCards"])




def _open_app(page, port):
    page.config(port)
    page.goto(page.base_url)
    page.get_by_text("Total Agents", exact=True).wait_for()
    page.get_by_text(VIEW_REGISTRY, exact=True).wait_for()


def _publish_dialog(page, name):
    row = page.get_by_role("row").filter(has_text=name)
    row.get_by_text("Publish Review", exact=True).click()
    page.get_by_text("Review & Publish", exact=True).wait_for()
    return row


# ---------------------------------------------------------------------------
def test_frontend_001_lists_agents_with_publish_status(page, registry_factory):
    """[FIT-registry-center-mgmt-frontend-001] Management app lists agents with publish status (P0)"""
    reg = _web_registry(registry_factory, "web1", agent_approval=True)
    _seed(reg, "ui-pub-1", "ui-pending-1", publish=("ui-pub-1",))
    _open_app(page, reg.port)

    for label in ("Total Agents", "Service Layer", "Network Layer", "Organizations"):
        page.get_by_text(label, exact=True).first.wait_for()
    assert "Failed to load agents" not in page.inner_text("body")

    table = page.get_by_role("table")
    pub = table.get_by_role("row").filter(has_text="ui-pub-1")
    pend = table.get_by_role("row").filter(has_text="ui-pending-1")
    pub.get_by_text("Published", exact=True).wait_for()
    pend.get_by_text("Pending Review", exact=True).wait_for()

    # Tabs filter by layer; cards without one land in OTHER / UNSPECIFIED.
    page.locator('button:has-text("OTHER")').click()
    page.get_by_role("row").filter(has_text="ui-pub-1").wait_for()
    page.locator('button:has-text("SERVICE LAYER")').click()
    page.wait_for_function("() => !document.body.innerText.includes('ui-pub-1')")
    page.locator('button:has-text("ALL")').click()
    page.get_by_role("row").filter(has_text="ui-pub-1").wait_for()
    page.get_by_text("Cards", exact=True).click()
    page.get_by_text("ui-pub-1", exact=True).first.wait_for()
    page.get_by_text("ui-pending-1", exact=True).first.wait_for()
    page.get_by_text("Table", exact=True).click()
    page.get_by_role("row").filter(has_text="ui-pending-1").wait_for()

    for n in ("ui-pub-1", "ui-pending-1"):
        reg.delete(f"{CARDS}/{ORG}/{n}", expect=200)
    page.reload()
    page.get_by_text("Total Agents", exact=True).wait_for()
    page.wait_for_function(
        "() => !document.body.innerText.includes('ui-pub-1') && !document.body.innerText.includes('ui-pending-1')")
    assert _manage_names(reg) == []


def test_frontend_002_reviewer_publishes_an_agent(page, registry_factory):
    """[FIT-registry-center-mgmt-frontend-002] Reviewer publishes an agent from the management UI (P0)"""
    reg = _web_registry(registry_factory, "web2", agent_approval=True)
    _seed(reg, "ui-agent-1")
    _open_app(page, reg.port)

    row = _publish_dialog(page, "ui-agent-1")
    confirm = page.get_by_text("Confirm & Publish", exact=True)
    # The remark is mandatory: with an empty one the confirm action is disabled.
    assert confirm.is_disabled(), "Confirm & Publish must be disabled for an empty remark"
    page.get_by_text("Cancel", exact=True).click()
    page.get_by_text("Pending Review", exact=True).wait_for()
    detail = reg.get(f"{CARDS}/{ORG}/ui-agent-1", expect=200).json()
    assert detail == {"agentCards": []}, detail  # nothing was published

    _publish_dialog(page, "ui-agent-1")
    page.get_by_placeholder("Enter the reason for approving this agent...").fill("approved for release")
    page.get_by_text("Confirm & Publish", exact=True).click()
    page.get_by_text("Review & Publish", exact=True).wait_for(state="hidden")
    page.get_by_text("Published", exact=True).first.wait_for()

    page.reload()
    page.get_by_text("Published", exact=True).first.wait_for()
    assert [c["name"] for c in reg.get(f"{CARDS}/{ORG}/ui-agent-1", expect=200).json()["agentCards"]] == ["ui-agent-1"]

    r = reg.delete(f"{CARDS}/{ORG}/ui-agent-1", expect=200)
    assert r.json().get("deleted") is True, r.json()
    page.reload()
    page.get_by_text("Total Agents", exact=True).wait_for()
    page.wait_for_function("() => !document.body.innerText.includes('ui-agent-1')")


def test_frontend_003_heartbeat_monitor_shows_states_and_thresholds(page, registry_factory):
    """[FIT-registry-center-mgmt-frontend-003] Heartbeat monitor shows states and thresholds (P1)"""
    reg = _web_registry(registry_factory, "web3", heartbeat={"interval": 5, "failure.threshold": 2, "grace.period": 0})
    for n in ("ui-hb-a", "ui-hb-b"):
        reg.post(CARDS, json={"agentCards": [card(n)]}, expect=201)
        reg.post(f"{CARDS}/{ORG}/{n}/heartbeat", json={}, expect=200)

    def beat_b_forever():
        # Keep one agent alive so the monitor keeps receiving events; the
        # other one stops beating and is driven through suspect -> offline.
        while not stop_b.wait(2.0):
            try:
                reg.post(f"{CARDS}/{ORG}/ui-hb-b/heartbeat", json={})
            except Exception:
                return

    stop_b = threading.Event()
    worker = threading.Thread(target=beat_b_forever, daemon=True)
    worker.start()
    try:
        _open_app(page, reg.port)
        page.get_by_text(VIEW_HEARTBEAT, exact=True).click()
        page.locator("span.group", has_text="Config info").first.wait_for()
        for label in ("HEALTHY", "SUSPECT", "OFFLINE"):
            page.locator(f"text={label}").first.wait_for()
        row_a = page.get_by_role("row").filter(has_text="ui-hb-a")
        row_a.get_by_text("HEALTHY").wait_for()

        # The configured threshold is surfaced by the hover tooltip; the
        # interval and grace period are returned by the health API but the
        # tooltip only carries sweep and threshold, so they are checked there.
        page.locator("span.group", has_text="Config info").first.hover()
        page.get_by_text(re.compile(r"^Threshold: 2$")).wait_for()
        page.get_by_text(re.compile(r"^Sweep: \d+s$")).wait_for()
        cfg = reg.get("/rest/v1/registry-center/agents/health", expect=200).json()["config"]
        assert (cfg["interval"], cfg["failure_threshold"], cfg["grace_period"]) == (5, 2, 0), cfg

        # ui-hb-a stops beating: suspect after the threshold, offline after the sweep.
        row_a.get_by_text("OFFLINE").wait_for(timeout=60000)
        page.locator("text=OFFLINE").first.wait_for()
        row_a.get_by_text("View history", exact=True).click()
        page.get_by_text("Chronological left to right, up to 10 events", exact=True).wait_for()
        hist = page.inner_text("body")
        hist = hist.upper()
        assert "SUSPECT" in hist and "OFFLINE" in hist and "HEALTHY" in hist, hist[-700:]

        # The history expands inline; the same action collapses it.
        row_a.get_by_text("View history", exact=True).click()
        page.get_by_text("Chronological left to right, up to 10 events", exact=True).wait_for(state="hidden")

        # The live view keeps updating through the server-sent event stream.
        row_b = page.get_by_role("row").filter(has_text="ui-hb-b")
        row_b.get_by_text("HEALTHY").wait_for()

        for n in ("ui-hb-a", "ui-hb-b"):
            reg.delete(f"{CARDS}/{ORG}/{n}", expect=200)
        assert reg.get("/rest/v1/registry-center/agents/health", expect=200).json()["agents"] == []
        # A reload lands on the registry view; the monitor opens from its switch.
        page.reload()
        page.get_by_text(VIEW_HEARTBEAT, exact=True).click()
        page.get_by_text("No heartbeat-monitored agents", exact=True).wait_for()
    finally:
        stop_b.set()
        worker.join(timeout=5)


def test_frontend_004_review_trail_modal_shows_transitions(page, registry_factory):
    """[FIT-registry-center-mgmt-frontend-004] Review trail modal shows transitions and reasons (P1)"""
    reg = _web_registry(registry_factory, "web4", agent_approval=True)
    _seed(reg, "ui-agent-2")
    reg.post(f"{CARDS}/{ORG}/ui-agent-2/publish", json={"remark": "first approval"}, expect=200)
    reg.post(f"{CARDS}/{ORG}/ui-agent-2/deprecate", json={"remark": "policy removal"}, expect=200)
    url = REVIEW.format(org=ORG, name="ui-agent-2")
    before = reg.get(url, expect=200).json()
    _open_app(page, reg.port)

    page.get_by_role("row").filter(has_text="ui-agent-2").get_by_text("Trail", exact=True).click()
    page.get_by_text("Review Trail", exact=True).wait_for()
    page.get_by_text("Current status", exact=True).wait_for()
    modal = page.inner_text("body")
    assert "Deprecated" in modal, modal
    assert modal.index("policy removal") < modal.index("first approval"), "newest first"
    assert "Published → Deprecated" in modal and "Pending Review → Published" in modal, modal

    page.get_by_text("Review Trail", exact=True).press("Escape")
    assert len(reg.get(url, expect=200).json()["history"]) == len(before["history"])

    r = reg.delete(f"{CARDS}/{ORG}/ui-agent-2", expect=200)
    assert r.json().get("deleted") is True
    assert reg.get(url).status_code == 404


def test_frontend_005_search_tabs_and_view_toggle(page, registry_factory):
    """[FIT-registry-center-mgmt-frontend-005] Search, tabs and view toggle stay consistent (P2)"""
    reg = _web_registry(registry_factory, "web5")
    _seed(reg, "ui-search-1", "ui-search-2", layer="service")
    _seed(reg, "ui-search-3", org="org-b")
    _seed(reg, "ui-other-1", layer="network")
    _seed(reg, "ui-other-2")
    _open_app(page, reg.port)

    box = page.get_by_placeholder("Search by agent name, description or skill...")
    box.fill("ui-search")
    page.wait_for_function("() => document.body.innerText.split('ui-search').length - 1 === 3")
    assert "ui-other-1" not in page.inner_text("body")
    assert page.get_by_text("Total Agents", exact=True).first.is_visible()
    body = page.inner_text("body")
    total_idx = body.index("Total Agents")
    assert body[total_idx - 4:total_idx].strip().endswith("5"), body[total_idx - 10:total_idx]

    page.get_by_text("Cards", exact=True).click()
    for n in ("ui-search-1", "ui-search-2", "ui-search-3"):
        page.get_by_text(n, exact=True).first.wait_for()
    assert "ui-other-1" not in page.inner_text("body")
    page.get_by_text("Table", exact=True).click()
    for n in ("ui-search-1", "ui-search-2", "ui-search-3"):
        page.get_by_role("row").filter(has_text=n).wait_for()

    box.fill("")
    page.wait_for_function("() => ['ui-search-1','ui-search-2','ui-search-3','ui-other-1','ui-other-2'].every(n => document.body.innerText.includes(n))")

    for n, org in (("ui-search-1", ORG), ("ui-search-2", ORG), ("ui-search-3", "org-b"), ("ui-other-1", ORG), ("ui-other-2", ORG)):
        reg.delete(f"{CARDS}/{org}/{n}", expect=200)
    assert _manage_names(reg) == []


def test_frontend_006_unreachable_backend_shows_load_error(page, registry_factory):
    """[FIT-registry-center-mgmt-frontend-006] Unreachable backend shows a load error state (P2)

    The app is served behind the documented same-origin proxy, which is pointed
    at a port nobody listens on. The expected result is an explicit load-error
    notice; the app's error notice is a toast, so the case samples the DOM for
    the toast's whole lifetime instead of relying on a single read.
    """
    reg = _web_registry(registry_factory, "web6", agent_approval=True)
    _seed(reg, "ui-err-1", publish=("ui-err-1",))
    dead = _closed_port()
    try:
        page.config(dead.getsockname()[1])
        page.goto(page.base_url)
        page.get_by_text("Total Agents", exact=True).wait_for()
        page.get_by_text("No agents found", exact=True).wait_for()
        assert "ui-err-1" not in page.inner_text("body")  # no stale rows
        assert not page.errors, page.errors
        notice = _wait_for_text(page, re.compile(r"Failed to load agents"), timeout_s=6.0)
        assert notice, "the registry never reports that the backend could not be reached"
        assert _manage_names(reg) == ["ui-err-1"]

        # Recovery: the proxy target comes back (same origin, same app state).
        page.config(reg.port)
        page.reload()
        page.get_by_text("ui-err-1").first.wait_for(timeout=30000)
        assert _manage_names(reg) == ["ui-err-1"]
        reg.delete(f"{CARDS}/{ORG}/ui-err-1", expect=200)
    finally:
        dead.close()


def _wait_for_text(page, pattern, timeout_s):
    """Poll the DOM (toast lifetime is 3.2s; it may be missed by a single read)."""
    import time as _time
    end = _time.time() + timeout_s
    while _time.time() < end:
        if page.evaluate("p => new RegExp(p).test(document.body.innerText)", pattern.pattern):
            return True
        _time.sleep(0.1)
    return False


def test_frontend_006b_direct_ip_mode_is_blocked_by_cors(page, registry_factory):
    """[FIT-registry-center-mgmt-frontend-006b] Direct IP mode must load agents from the configured backend (P2)

    The Settings dialog offers Direct IP as a connection mode. The registry
    answers the browser's cross-origin read with no CORS headers, so the app
    shows an empty registry and no error. This case asserts the documented
    behaviour (the configured backend's agents are listed) and is expected to
    fail until the registry sends CORS headers or the app reports the failure.
    """
    reg = _web_registry(registry_factory, "web6b")
    _seed(reg, "ui-dip-1")
    page.config(reg.port, mode="ip")
    page.goto(page.base_url)
    page.get_by_text("Total Agents", exact=True).wait_for()
    page.get_by_text("ui-dip-1", exact=True).first.wait_for(timeout=15000)
    assert _manage_names(reg) == ["ui-dip-1"]
    reg.delete(f"{CARDS}/{ORG}/ui-dip-1", expect=200)


def _closed_port():
    """A bound-but-not-listening socket: connections are refused for the whole case."""
    s = socket.socket()
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind(("127.0.0.1", 0))
    return s


def test_frontend_007_ops_metrics_and_audit_views_are_absent(page, registry_factory):
    """[FIT-registry-center-mgmt-frontend-007] Ops metrics and audit views are absent (P2)"""
    reg = _web_registry(registry_factory, "web7", agent_approval=True)
    _seed(reg, "ui-ops-1", "ui-ops-2", publish=("ui-ops-1",))
    AUDIT = "/rest/v1/registry-center/operation-logs"
    _open_app(page, reg.port)
    audit_before = len(reg.get(AUDIT, expect=200).json()["operationLogs"])

    # Both documented views are reachable and the registry view restores its rows.
    page.get_by_text(VIEW_HEARTBEAT, exact=True).click()
    page.get_by_text(VIEW_HEARTBEAT, exact=True).wait_for()
    page.get_by_text(VIEW_REGISTRY, exact=True).click()
    page.get_by_role("row").filter(has_text="ui-ops-1").wait_for()

    body = page.inner_text("body").lower()
    for absent in ("audit", "metrics", "operation log", "operation-log"):
        assert absent not in body, (absent, body[:400])
    page.requests_seen.clear()
    page.get_by_text(VIEW_HEARTBEAT, exact=True).click()
    page.wait_for_timeout(1000)
    page.get_by_text(VIEW_REGISTRY, exact=True).click()
    page.wait_for_timeout(1000)
    assert not [u for u in page.requests_seen if "operation-logs" in u], page.requests_seen

    # Navigating the app is a read-only activity for the audit log.
    audit_after = len(reg.get(AUDIT, expect=200).json()["operationLogs"])
    assert audit_after == audit_before, (audit_before, audit_after)

    for n in ("ui-ops-1", "ui-ops-2"):
        r = reg.delete(f"{CARDS}/{ORG}/{n}", expect=200)
        assert r.json()["deleted"] is True
