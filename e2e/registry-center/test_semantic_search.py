"""FIT-registry-center-semantic-search-001..006: task-based retrieval.

The selection model is the local deterministic mock, so every assertion is
made on the agent set and its order, never on model-generated text. Approval
is enabled so registration leaves a card pending until it is published. The
vector index is left off: with approval enabled the authoritative record
store must answer the status of every candidate, and the service rejects
semantic search with 503 when registry.use_vectordb=true.
"""
import sys
from pathlib import Path

import pytest

from conftest import ORG, card, register

CARDS = "/rest/v1/registry-center/agent-cards"
MANAGE = "/rest/v1/registry-center/agent-cards/manage"
SEMANTIC = f"{CARDS}/semantic-query"
LAYER = "/rest/v1/registry-center/agent-cards-with-layer"
LAYER_SEMANTIC = f"{LAYER}/semantic-query"
TASK = "optimize RAN energy consumption"


def _names(reg, **params):
    return [c["name"] for c in reg.get(CARDS, params=params, expect=200).json()["agentCards"]]


def _publish(reg, name, remark="approved"):
    return reg.post(f"{CARDS}/{ORG}/{name}/publish", json={"remark": remark})


def _register_layer(reg, name, layer):
    return reg.post(CARDS, json={"agentCards": [{"agentCard": card(name), "layer": layer}]}, expect=201).json()


def _manage(reg):
    return {a["name"]: a for a in reg.get(MANAGE, expect=200).json()["agentCards"]}


def _manage_counts(reg):
    return reg.get(MANAGE, expect=200).json()["statusCounts"]


# ---------------------------------------------------------------------------
@pytest.mark.needs_model
def test_semantic_search_001_returns_only_the_published_agent(registry_factory):
    """[FIT-registry-center-semantic-search-001] Semantic search returns only the published agent (P0)"""
    reg = registry_factory("ss1", agent_approval=True)
    p = register(reg, card("ss-published-ran"))["results"][0]
    q = register(reg, card("ss-pending-ran"))["results"][0]
    assert p["status"] == "registered" and q["status"] == "registered", (p, q)

    assert _names(reg) == []  # both cards are pending
    assert _publish(reg, "ss-published-ran").status_code == 200

    listed = _names(reg)
    assert "ss-published-ran" in listed and "ss-pending-ran" not in listed, listed

    r = reg.post(SEMANTIC, params={"top_n": 10}, json={"task": TASK}, expect=200)
    body = r.json()
    assert set(body) == {"agentCards"}, body.keys()
    assert "ss-pending-ran" not in [c["name"] for c in body["agentCards"]], body
    assert "ss-published-ran" in [c["name"] for c in body["agentCards"]], body
    for c in body["agentCards"]:
        assert "publishStatus" not in c and "status" not in c, c.keys()

    for n in ("ss-published-ran", "ss-pending-ran"):
        reg.delete(f"{CARDS}/{ORG}/{n}", expect=200)
    assert _names(reg) == []


@pytest.mark.needs_model
def test_semantic_search_002_layer_aware_query_filters_pending_cards(registry_factory):
    """[FIT-registry-center-semantic-search-002] Layer-aware semantic query filters pending cards (P0)"""
    reg = registry_factory("ss2", agent_approval=True)
    _register_layer(reg, "ss-layer-pub", "service")
    _register_layer(reg, "ss-layer-pending", "network")
    assert _publish(reg, "ss-layer-pub").status_code == 200

    r = reg.post(LAYER_SEMANTIC, json={"task": "optimize RAN energy", "layer": "service"}, expect=200)
    body = r.json()
    assert {"agents", "count"} <= set(body) and body["count"] == len(body["agents"]), body.keys()
    assert [a["agentCard"]["name"] for a in body["agents"]] == ["ss-layer-pub"], body
    for a in body["agents"]:
        assert set(a) >= {"agentCard", "layer"} and a["layer"] == "service", a

    r = reg.post(LAYER_SEMANTIC, json={})
    assert r.status_code == 422 and "task is required for semantic queries" in r.text, (r.status_code, r.text)

    r = reg.post(LAYER, json={"layer": "network"}, expect=200)
    names = [a["agentCard"]["name"] for a in r.json()["agents"]]
    assert names == [], names  # the only network-layer record is still pending

    for n in ("ss-layer-pub", "ss-layer-pending"):
        reg.delete(f"{CARDS}/{ORG}/{n}", expect=200)


@pytest.mark.needs_model
def test_semantic_search_003_custom_retrieve_handler_output_is_filtered(registry_factory, workroot):
    """[FIT-registry-center-semantic-search-003] Custom retrieve handler output is still filtered (P1)"""
    launcher = workroot / "custom_retrieve_launcher.py"
    launcher.write_text(
        "from common.custom.custom_handle import BaseHandler, HandlerRegistry\n"
        "from common.custom.interface_type import InterfaceType\n"
        "from agent_registry.registry_instance import get_registry\n\n\n"
        "class FixedOrderHandler(BaseHandler):\n"
        "    async def handle(self, task, top_n):\n"
        "        core = get_registry()\n"
        "        out = []\n"
        "        for name in ('pub-a', 'pending-b', 'pub-c'):\n"
        "            found = core.find_exact(name, 'test-org')  # -> list of matching cards\n"
        "            if found:\n"
        "                out.append(found[0])\n"
        "        return out\n\n\n"
        "HandlerRegistry.register(InterfaceType.RETRIEVE, FixedOrderHandler)\n\n\n"
        "from agent_registry import start  # noqa: E402\n"
        "start.main()\n",
        encoding="utf-8",
    )
    reg = registry_factory("ss3", agent_approval=True, launcher=launcher)
    for n in ("pub-a", "pending-b", "pub-c"):
        register(reg, card(n))
    for n in ("pub-a", "pub-c"):
        assert _publish(reg, n).status_code == 200

    r = reg.post(SEMANTIC, json={"task": "anything"}, expect=200)
    assert [c["name"] for c in r.json()["agentCards"]] == ["pub-a", "pub-c"], r.text

    reg.restart()  # default handler set
    r = reg.post(SEMANTIC, json={"task": "anything"}, expect=200)
    names = [c["name"] for c in r.json()["agentCards"]]
    assert names == ["pub-a", "pub-c"], r.text

    assert sorted(_names(reg)) == ["pub-a", "pub-c"]
    assert _names(reg, name="pending-b") == []

    for n in ("pub-a", "pending-b", "pub-c"):
        reg.delete(f"{CARDS}/{ORG}/{n}", expect=200)


def test_semantic_search_004_publish_status_changes_apply_to_list_and_detail(registry_factory):
    """[FIT-registry-center-semantic-search-004] Publish status changes apply to list and detail (P0)"""
    reg = registry_factory("ss4", agent_approval=True)
    register(reg, card("ss-state-1"))
    detail = f"{CARDS}/{ORG}/ss-state-1"

    assert _names(reg) == []
    assert reg.get(detail, expect=200).json() == {"agentCards": []}

    r = _publish(reg, "ss-state-1")
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "success" and r.json()["publishStatus"] == "published", r.json()

    assert _names(reg) == ["ss-state-1"]
    assert [c["name"] for c in reg.get(detail, expect=200).json()["agentCards"]] == ["ss-state-1"]
    entry, counts = _manage(reg)["ss-state-1"], _manage_counts(reg)
    assert entry["publishStatus"] == "published" and counts["published"] >= 1, (entry, counts)

    r = reg.post(f"{detail}/deprecate", json={"remark": "decommissioned"}, expect=200)
    assert r.json()["publishStatus"] == "deprecated", r.json()
    assert _names(reg) == []
    assert reg.get(detail, expect=200).json() == {"agentCards": []}
    assert _manage(reg)["ss-state-1"]["publishStatus"] == "deprecated"

    r = reg.delete(detail, expect=200)
    assert r.json().get("deleted") is True, r.json()
    assert "ss-state-1" not in _manage(reg)


@pytest.mark.needs_model
def test_semantic_search_005_no_published_match_returns_empty(registry_factory):
    """[FIT-registry-center-semantic-search-005] Search with no published match returns empty (P1)"""
    reg = registry_factory("ss5", agent_approval=True)
    task = "satellite link budget planning"
    for n in ("ss-empty-1", "ss-empty-2"):
        res = register(reg, card(n, description=f"Plans {task} for ground stations"))["results"][0]
        assert res["status"] == "registered", res

    r = reg.post(SEMANTIC, json={"task": task})
    assert r.status_code == 200, (r.status_code, r.text)
    assert r.json() == {"agentCards": []}, r.text
    assert list(r.json()) == ["agentCards"]

    for n in ("ss-empty-1", "ss-empty-2"):
        reg.delete(f"{CARDS}/{ORG}/{n}", expect=200)


@pytest.mark.needs_model
def test_semantic_search_006_invalid_query_input_is_rejected(registry_factory):
    """[FIT-registry-center-semantic-search-006] Invalid semantic query input is rejected with 422 (P2)"""
    reg = registry_factory("ss6")
    register(reg, card("ss-guard"))
    before = reg.get(CARDS, expect=200).json()
    counts_before = _manage_counts(reg)

    msg = "task must be a non-empty string of at most 10000 characters"
    for body in ({"task": ""}, {"task": "x" * 10001}):
        r = reg.post(SEMANTIC, json=body)
        assert r.status_code == 422 and msg in r.text, (r.status_code, r.text[:300])
    for top_n in (0, 51):
        r = reg.post(SEMANTIC, params={"top_n": top_n}, json={"task": TASK})
        assert r.status_code == 422 and ("Input should be greater than or equal to 1" in r.text or
                                         "Input should be less than or equal to 50" in r.text), (r.status_code, r.text[:300])

    assert reg.get(CARDS, expect=200).json() == before
    assert _manage_counts(reg) == counts_before
    reg.delete(f"{CARDS}/{ORG}/ss-guard", expect=200)
