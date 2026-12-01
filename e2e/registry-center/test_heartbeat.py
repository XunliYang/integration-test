"""FIT-registry-center-heartbeat-001..007: liveness detection and change broadcast.

Heartbeat timing is driven by short intervals (interval/threshold/sweep set per
case); the transitions are asserted through the history endpoint, never against
a wall-clock bound, because the suspect window is only interval + grace wide.
"""
import hashlib
import hmac
import json
import re
import time

import pytest

from conftest import ORG, card, deliveries, wait_for_delivery, wait_until

HB = "/rest/v1/registry-center/agents/health"
CARDS = "/rest/v1/registry-center/agent-cards"
SUBS = "/rest/v1/registry-center/subscriptions"


def _health(reg, name):
    r = reg.get(HB, params={"name": name})
    assert r.status_code == 200, r.text
    return next((a for a in r.json()["agents"] if a["name"] == name), None)


def _wait_status(reg, name, status, timeout=40):
    return wait_until(lambda: (a := _health(reg, name)) and a["health_status"] == status and a or None,
                      timeout=timeout, interval=0.5, message=f"{name} to become {status}")


def _history(reg, name, **params):
    r = reg.get(f"{HB}/history", params={"name": name, **params})
    assert r.status_code == 200, r.text
    return r.json()["history"]


def _transitions(entries):
    return [(e["previous_health_status"], e["health_status"]) for e in entries]


def _transitions_for(entries, name):
    return _transitions([e for e in entries if e.get("name") == name])


# ---------------------------------------------------------------------------
def test_heartbeat_001_report_echoes_detection_config(registry_factory):
    """[FIT-registry-center-heartbeat-001] Heartbeat report echoes detection config (P0)"""
    reg = registry_factory("hb1", heartbeat={"interval": 5, "failure.threshold": 2, "grace.period": 0})
    name = "hb-agent-1"
    reg.post(CARDS, json={"agentCards": [card(name)]}, expect=201)

    r = reg.post(f"{CARDS}/{ORG}/{name}/heartbeat", expect=200)
    body = r.json()
    assert body["heartbeat_enabled"] is True, body
    assert (body["interval"], body["failure_threshold"], body["grace_period"]) == (5, 2, 0), body
    assert body["health_status"] == "healthy" and body.get("server_time"), body

    lst = reg.get(HB, params={"status": "healthy"}, expect=200).json()
    assert lst["config"]["interval"] == 5 and lst["config"]["failure_threshold"] == 2 and lst["config"]["grace_period"] == 0, lst["config"]
    agent = next(a for a in lst["agents"] if a["name"] == name)
    assert agent["health_status"] == "healthy" and agent.get("last_heartbeat_at"), agent

    reg.delete(f"{CARDS}/{ORG}/{name}", expect=200)
    assert _health(reg, name) is None


def test_heartbeat_002_agent_past_failure_threshold_becomes_offline(registry_factory):
    """[FIT-registry-center-heartbeat-002] Agent past the failure threshold becomes offline (P0)"""
    reg = registry_factory("hb2", heartbeat={"interval": 3, "failure.threshold": 2, "grace.period": 0, "sweep.interval": 1, "hide.unhealthy.results": True})
    name = "hb-agent-2"
    reg.post(CARDS, json={"agentCards": [card(name)]}, expect=201)
    r = reg.post(f"{CARDS}/{ORG}/{name}/heartbeat", expect=200)
    assert r.json()["health_status"] == "healthy"

    offline = _wait_status(reg, name, "offline")
    assert offline.get("status_changed_at"), offline

    # history is newest first: offline<-suspect, suspect<-healthy
    hist = wait_until(lambda: (h := _history(reg, name)) and _transitions_for(h, name)[:2] == [("suspect", "offline"), ("healthy", "suspect")] and h or None,
                      timeout=10, message="healthy->suspect->offline in the history")
    for e in hist:
        assert e["previous_health_status"] and e["health_status"] and e.get("changed_at"), e

    lst = reg.get(HB, params={"status": "offline"}, expect=200).json()
    assert [a["name"] for a in lst["agents"]] == [name], lst

    # hidden from discovery while still reported by agents/health
    disc = reg.get(CARDS, params={"name": name}, expect=200).json()["agentCards"]
    assert [c["name"] for c in disc] == [], disc
    assert _health(reg, name)["health_status"] == "offline"

    reg.delete(f"{CARDS}/{ORG}/{name}", expect=200)
    assert _health(reg, name) is None


def _sign(secret, timestamp, body):
    return "sha256=" + hmac.new(secret.encode("utf-8"), f"{timestamp}.".encode("utf-8") + body, hashlib.sha256).hexdigest()


def test_heartbeat_003_registration_change_is_delivered_to_subscriber(registry_factory, receiver):
    """[FIT-registry-center-heartbeat-003] Registration change is delivered to a subscriber (P0)"""
    secret = "e2e-webhook-secret-0123456789"
    reg = registry_factory("bc3", broadcast={"allow.http.callbacks": True, "callback.allowlist": "127.0.0.1"})
    s = reg.post(SUBS, json={"callback_url": receiver["url"], "event_types": ["AGENT_REGISTERED"],
                             "filters": {"organizations": [ORG]}, "secret": secret}, expect=201).json()
    assert re.fullmatch(r"sub_[0-9a-f]{20}", s["subscription_id"]), s
    assert s["callback_url"] == receiver["url"] and s["event_types"] == ["AGENT_REGISTERED"], s
    assert secret not in json.dumps(s), "the secret must never be echoed"

    name = "bc-agent-1"
    r = reg.post(CARDS, json={"agentCards": [card(name)]}, expect=201)
    assert r.json()["results"][0]["status"] == "published", r.text

    got = wait_for_delivery(1)
    d = got[0]
    body = json.loads(d["body"])
    assert body["subscription_id"] == s["subscription_id"], body
    events = body["events"]
    assert [e["event_type"] for e in events] == ["AGENT_REGISTERED"] and events[0]["data"]["name"] == name, events
    h = {k.lower(): v for k, v in d["headers"].items()}
    assert h["x-registry-event-id"] == events[0]["event_id"]
    assert h["x-registry-timestamp"] and h["x-registry-signature"] == _sign(secret, h["x-registry-timestamp"], d["body"]), h

    ch = reg.get("/rest/v1/registry-center/changes", params={"since": 0}, expect=200).json()
    ev = next(c for c in ch["changes"] if c["event_type"] == "AGENT_REGISTERED" and c["data"]["name"] == name)
    assert ev["registry_version"] > 0 and ch["next_since"] >= ev["registry_version"], (ev["registry_version"], ch["next_since"])

    reg.delete(f"{SUBS}/{s['subscription_id']}", expect=200)
    reg.delete(f"{CARDS}/{ORG}/{name}", expect=200)
    time.sleep(3)
    n = len(deliveries())
    time.sleep(3)
    assert len(deliveries()) == n, "no further delivery after unsubscribe"


def test_heartbeat_004_health_transition_history_records_state_changes(registry_factory):
    """[FIT-registry-center-heartbeat-004] Health transition history records state changes (P1)"""
    reg = registry_factory("hb4", heartbeat={"interval": 3, "failure.threshold": 2, "grace.period": 0, "sweep.interval": 1})
    name = "hb-agent-3"
    reg.post(CARDS, json={"agentCards": [card(name)]}, expect=201)
    reg.post(f"{CARDS}/{ORG}/{name}/heartbeat", expect=200)
    _wait_status(reg, name, "offline")

    r = reg.post(f"{CARDS}/{ORG}/{name}/heartbeat", expect=200)
    assert r.json()["health_status"] == "healthy", r.text

    hist = wait_until(lambda: (h := _history(reg, name, limit=10)) and ("offline", "healthy") in _transitions_for(h, name) and h or None,
                      timeout=10, message="recovery entry")
    seq = _transitions_for(hist, name)
    for pair in [("healthy", "suspect"), ("suspect", "offline"), ("offline", "healthy")]:
        assert pair in seq, (pair, seq)
    for e in hist:
        if e.get("name") == name:
            assert e["previous_health_status"] and e["health_status"] and e.get("changed_at"), e

    reg.delete(f"{CARDS}/{ORG}/{name}", expect=200)
    assert _history(reg, name) == []


def test_heartbeat_005_subscription_filters_limit_delivered_events(registry_factory, receiver):
    """[FIT-registry-center-heartbeat-005] Subscription filters limit delivered change events (P1)"""
    org_a, org_b = "org-a", "org-b"
    reg = registry_factory("bc5", broadcast={"allow.http.callbacks": True, "callback.allowlist": "127.0.0.1"})
    s = reg.post(SUBS, json={"callback_url": receiver["url"], "event_types": ["AGENT_REGISTERED"],
                             "filters": {"organizations": [org_a]}}, expect=201).json()
    # the echo carries both filter slots; the tag slot is empty for this subscription
    assert s["filters"]["organizations"] == [org_a], s

    reg.post(CARDS, json={"agentCards": [card("bc-filter-b", org_b)]}, expect=201)
    time.sleep(2.0 + 3)  # debounce window plus a retry budget
    assert deliveries() == [], "an org-b registration must not be delivered"

    reg.post(CARDS, json={"agentCards": [card("bc-filter-a", org_a)]}, expect=201)
    got = wait_for_delivery(1)
    time.sleep(3)
    assert len(deliveries()) == 1, deliveries()
    ev = json.loads(got[0]["body"])["events"]
    assert [e["data"]["name"] for e in ev] == ["bc-filter-a"], ev

    reg.delete(f"{CARDS}/{org_b}/bc-filter-b", expect=200)
    reg.delete(f"{CARDS}/{org_a}/bc-filter-a", expect=200)
    reg.delete(f"{SUBS}/{s['subscription_id']}", expect=200)


def test_heartbeat_006_unlisted_callback_host_is_rejected(registry_factory, receiver):
    """[FIT-registry-center-heartbeat-006] Unlisted callback host is rejected on subscription (P2)"""
    reg = registry_factory("bc6", broadcast={"allow.http.callbacks": False, "callback.allowlist": "127.0.0.1"})
    base = {"event_types": ["AGENT_REGISTERED"]}
    # The HTTP switch is evaluated before the allowlist (callback_policy.py), so the
    # allowlist rejection is only reachable through an https URL; an http URL to the
    # unlisted host reports the HTTP switch first.
    r = reg.post(SUBS, json={**base, "callback_url": "https://192.0.2.10:9999/hook"})
    assert r.status_code == 422 and "not authorized by broadcast.callback.allowlist" in r.text, (r.status_code, r.text)
    r = reg.post(SUBS, json={**base, "callback_url": "http://192.0.2.10:9999/hook"})
    assert r.status_code == 422 and "HTTP callbacks are disabled; use HTTPS" in r.text, (r.status_code, r.text)
    r = reg.post(SUBS, json={**base, "callback_url": receiver["url"]})
    assert r.status_code == 422 and "HTTP callbacks are disabled; use HTTPS" in r.text, (r.status_code, r.text)
    r = reg.post(SUBS, json=base)
    assert r.status_code == 422 and "callback_url is required" in r.text, (r.status_code, r.text)
    assert reg.get(SUBS, expect=200).json()["subscriptions"] == []


def test_heartbeat_007_heartbeat_for_unregistered_agent_returns_404(registry_factory):
    """[FIT-registry-center-heartbeat-007] Heartbeat for an unregistered agent returns 404 (P2)"""
    reg = registry_factory("hb7")
    r = reg.post(f"{CARDS}/{ORG}/hb-missing/heartbeat")
    assert r.status_code == 404 and "Agent not found" in r.text, (r.status_code, r.text)
    assert _health(reg, "hb-missing") is None
    assert _history(reg, "hb-missing") == []
    assert reg.get(f"{CARDS}/{ORG}/hb-missing", expect=200).json() == {"agentCards": []}
