"""Harness smoke test for the SQL backend: one PostgreSQL-backed instance must
come up against the process-level server and persist a card across restart."""
import uuid

from conftest import card, register


def test_harness_postgresql_backend_persists_across_restart(registry_factory, pg_db):
    reg = registry_factory("pg", persistence="postgresql", db_profile=dict(pg_db))
    name = f"pg-{uuid.uuid4().hex[:8]}"
    register(reg, card(name))
    rows = reg.sql("select count(*) from agent_card")
    assert rows[0][0] == 1, rows
    reg.restart()
    got = reg.get("/rest/v1/registry-center/agent-cards/manage")
    assert [c["name"] for c in got.json()["agentCards"]] == [name], got.text
