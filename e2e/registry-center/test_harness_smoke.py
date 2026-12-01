"""Harness smoke test: one registry-center instance must come up and accept CRUD.

Runs before the case files; a failure here means the process-level harness is
wrong, not the product.
"""
import pytest
import requests

from conftest import ORG, card, register


def test_harness_instance_comes_up_and_accepts_crud(registry_factory):
    reg = registry_factory("smoke", persistence="file")
    # /health is the unauthenticated readiness probe mounted on the app root;
    # it is the only route outside the /rest/v1/registry-center prefix.
    r = requests.get(reg.url("/health"), timeout=5)
    assert r.status_code == 200 and r.json() == {"status": "ok"}, r.text
    names = [f"smoke-{i}" for i in range(2)]
    for n in names:
        register(reg, card(n))
    got = reg.get("/rest/v1/registry-center/agent-cards", params={"org": ORG})
    assert got.status_code == 200, got.text
    listed = {c["name"] for c in got.json().get("agentCards", [])}
    assert set(names) <= listed, listed
    # Exact lookup and list share the {"agentCards": [...]} envelope.
    one = reg.get(f"/rest/v1/registry-center/agent-cards/{ORG}/smoke-0")
    assert one.status_code == 200 and [c["name"] for c in one.json()["agentCards"]] == ["smoke-0"], one.text
    for n in names:
        reg.delete(f"/rest/v1/registry-center/agent-cards/{ORG}/{n}")
    # Exact lookup never 404s: an unknown or unpublished name yields 200 with an
    # empty envelope (server.py get_agent), so "gone" is asserted as an empty set.
    gone = reg.get(f"/rest/v1/registry-center/agent-cards/{ORG}/smoke-0")
    assert gone.status_code == 200 and gone.json() == {"agentCards": []}, gone.text
    assert reg.get("/rest/v1/registry-center/agent-cards/manage").json()["agentCards"] == []
