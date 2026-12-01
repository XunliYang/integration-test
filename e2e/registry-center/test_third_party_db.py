"""FIT-registry-center-third-party-db-001..006: customer-managed database instances.

The replacement-store cases (004, 005) are decided before any vector client is
touched: core.py _require_authoritative_store raises on use_vectordb alone, so
they do not depend on a Milvus server being reachable.
"""
import psycopg2
import pytest
import json
import requests

from conftest import ORG, card, register

AUTH_STORE_MARK = "use_vectordb=true replaces the authoritative record store"


def _pg_admin(pg_db, sql: str, *args):
    con = psycopg2.connect(host=pg_db["host"], port=pg_db["port"], user="postgres", dbname="postgres", connect_timeout=5)
    con.autocommit = True
    try:
        with con.cursor() as cur:
            cur.execute(sql, args)
            return cur.fetchall()
    finally:
        con.close()


def test_third_party_db_001_external_mysql_serves_card_crud(registry_factory, mysql_db):
    """[FIT-registry-center-third-party-db-001] External MySQL instance serves AgentCard CRUD (P0)"""
    assert mysql_db["port"] != 3306, "the case requires a non-default port for the external instance"
    reg = registry_factory("extmysql", persistence="mysql", db_profile=dict(mysql_db), signing=True)
    assert requests.get(reg.url("/health"), timeout=5).json() == {"status": "ok"}
    log = reg.log_text()
    assert "MySQL connection pool initialized" in log, "startup log must report the MySQL pool"
    # The pool is reported without its address; the profile and a query through the
    # configured port carry the address evidence.
    assert json.loads((reg.workdir / "etc" / "conf" / "db" / "mysql.json").read_text())["port"] == mysql_db["port"]

    tables = {r[0] for r in reg.sql(f"select table_name from information_schema.tables where table_schema = '{mysql_db['database']}'")}
    assert {"agent_card", "tag", "agent_status_history"} <= tables, tables

    name = "test-ext-mysql-agent"
    r = reg.post("/rest/v1/registry-center/agent-cards", json={"agentCards": [card(name)]}, expect=201)
    assert r.json()["results"][0]["status"] == "published", r.text
    got = reg.get(f"/rest/v1/registry-center/agent-cards/{ORG}/{name}", expect=200)
    assert [c["name"] for c in got.json()["agentCards"]] == [name]
    assert reg.sql(f"select status from agent_card where name = '{name}'") == [("published",)]

    d = reg.delete(f"/rest/v1/registry-center/agent-cards/{ORG}/{name}", expect=200)
    assert d.json()["deleted"] is True
    assert reg.sql(f"select count(*) from agent_card where name = '{name}'") == [(0,)]


def test_third_party_db_002_missing_postgresql_database_is_created_at_startup(registry_factory, pg_db):
    """[FIT-registry-center-third-party-db-002] Missing PostgreSQL database is created at startup (P0)"""
    assert _pg_admin(pg_db, "select 1 from pg_database where datname = %s", pg_db["database"]) == [], "database must not pre-exist"
    reg = registry_factory("autocreate", persistence="postgresql", db_profile=dict(pg_db), signing=True)
    assert requests.get(reg.url("/health"), timeout=5).json() == {"status": "ok"}
    assert _pg_admin(pg_db, "select 1 from pg_database where datname = %s", pg_db["database"]) == [(1,)], "database must be created by startup"
    tables = {r[0] for r in reg.sql("select table_name from information_schema.tables where table_schema = 'public'")}
    assert "agent_card" in tables, tables

    name = "test-autocreate-agent"
    r = reg.post("/rest/v1/registry-center/agent-cards", json={"agentCards": [card(name)]}, expect=201)
    assert r.json()["results"][0]["status"] == "published", r.text
    got = reg.get(f"/rest/v1/registry-center/agent-cards/{ORG}/{name}", expect=200)
    assert [c["name"] for c in got.json()["agentCards"]] == [name]

    d = reg.delete(f"/rest/v1/registry-center/agent-cards/{ORG}/{name}", expect=200)
    assert d.json()["deleted"] is True


def test_third_party_db_003_milvus_backend_stores_card_embeddings(registry_factory):
    """[FIT-registry-center-third-party-db-003] Milvus backend stores AgentCard embeddings (P1)

    Milvus is the local milvus-lite build and the embedding comes from the
    harness's deterministic OpenAI-compatible endpoint, so the write path is
    exercised end to end without an external model. milvus-lite allows a single
    opener per database file, so the collection is inspected after the service
    has been stopped and the persisted entities are read back from disk.
    """
    pytest.importorskip("milvus_lite", reason="milvus-lite is not installed")
    reg = registry_factory("vec", persistence="file", use_vectordb=True, signing=True)
    assert requests.get(reg.url("/health"), timeout=5).json() == {"status": "ok"}
    name = "test-vec-agent"
    r = reg.post("/rest/v1/registry-center/agent-cards", json={"agentCards": [card(name)]}, expect=201)
    assert r.json()["results"][0]["status"] == "published", r.text
    reg.stop()

    from pymilvus import MilvusClient
    db = str(reg.workdir / "data" / "milvus_demo.db")
    client = MilvusClient(uri=db)
    try:
        assert client.has_collection("agent_card_collection")
        desc = client.describe_collection("agent_card_collection")
        emb = next(f for f in desc["fields"] if f["name"] == "embedding")
        assert emb["params"]["dim"] == 1024, emb
        assert client.list_indexes("agent_card_collection"), "collection must carry an index"
        client.load_collection("agent_card_collection")  # a fresh opener sees the collection released
        hits = client.query(collection_name="agent_card_collection", filter=f'name == "{name}"', output_fields=["name", "embedding"])
        assert len(hits) == 1, hits
        assert len(hits[0]["embedding"]) == 1024, "stored embedding must be 1024-dimensional"
        client.delete(collection_name="agent_card_collection", ids=[hits[0]["id"]])
        assert client.query(collection_name="agent_card_collection", filter=f'name == "{name}"', output_fields=["name"]) == []
    finally:
        client.close()


def _assert_authoritative_store_503(r, operation_hint: str | None = None):
    assert r.status_code == 503, f"expected 503, got {r.status_code}: {r.text[:300]}"
    body = r.json()
    msg = body["errors"]["error"][0]["errorMessage"]
    assert AUTH_STORE_MARK in msg, msg
    if operation_hint:
        assert operation_hint in msg, (operation_hint, msg)
    return msg


def test_third_party_db_004_vector_only_mode_refuses_authoritative_queries(registry_factory):
    """[FIT-registry-center-third-party-db-004] Vector-only mode refuses authoritative queries (P1)

    Precondition 2 of the case: one card is registered through the vector path
    first, so the discovery filter actually has a record to classify.
    """
    reg = registry_factory("veconly", persistence="file", use_vectordb=True)
    r = reg.post("/rest/v1/registry-center/agent-cards", json={"agentCards": [card("vec-only-agent")]})
    assert r.status_code == 201, r.text
    _assert_authoritative_store_503(reg.get("/rest/v1/registry-center/agent-cards"))
    _assert_authoritative_store_503(reg.get(f"/rest/v1/registry-center/agent-cards/{ORG}/vec-only-agent"))
    _assert_authoritative_store_503(reg.get(f"/rest/v1/registry-center/agent-cards/{ORG}/no-such-agent"))
    r = reg.post("/rest/v1/registry-center/agent-cards/semantic-query", json={"task": "query intent report"})
    _assert_authoritative_store_503(r)
    assert "agentCards" not in r.json(), "no agentCards may be fabricated from the index"


def test_third_party_db_004b_exact_name_query_in_vector_mode_is_not_a_500(registry_factory):
    """Companion probe for -004: a single-field exact query must not surface as an unhandled 500.

    GET /agent-cards?name=<x> takes the vector branch of RegistryCore.find_exact
    without the authoritative-store guard; the case table expects the same 503
    as the other authoritative reads.
    """
    reg = registry_factory("vecname", persistence="file", use_vectordb=True)
    r = reg.post("/rest/v1/registry-center/agent-cards", json={"agentCards": [card("vec-name-agent")]})
    assert r.status_code == 201, r.text
    _assert_authoritative_store_503(reg.get("/rest/v1/registry-center/agent-cards", params={"name": "vec-name-agent"}))
    _assert_authoritative_store_503(reg.get("/rest/v1/registry-center/agent-cards", params={"organization": ORG}))


def test_third_party_db_005_vector_similarity_ranking_is_not_available(registry_factory):
    """[FIT-registry-center-third-party-db-005] Vector similarity ranking is not available today (P2, automatable=No in the plan; probed anyway)"""
    reg = registry_factory("vecsim", persistence="file", use_vectordb=True)
    r = reg.post("/rest/v1/registry-center/agent-cards/semantic-query", json={"task": "reduce RAN energy consumption"})
    _assert_authoritative_store_503(r)
    # The candidate route is not registered: the framework answers with its default body.
    c = reg.post("/rest/v1/registry-center/agent-cards/similarity-search", json={"task": "reduce RAN energy consumption"})
    assert c.status_code == 404 and c.json() == {"detail": "Not Found"}, (c.status_code, c.text)


def test_third_party_db_006_invalid_db_profile_is_rejected_before_startup(registry_factory, pg_db):
    """[FIT-registry-center-third-party-db-006] Invalid DB profile is rejected before startup (P2)"""
    reg = registry_factory("profile", persistence="postgresql", db_profile=dict(pg_db))
    profile = reg.workdir / "etc" / "conf" / "db" / "postgresql.json"
    valid = profile.read_text()
    assert '"password"' not in valid.replace('"password_env"', ""), valid

    import json
    import socket

    def port_closed(port: int) -> bool:
        with socket.socket() as s:
            s.settimeout(1)
            return s.connect_ex(("127.0.0.1", port)) != 0

    def relaunch(expect_text: str, *, env: dict | None = None):
        reg.stop()
        port = reg.port
        reg._launch("profile", expect_up=False)
        deadline = __import__("time").time() + 30
        while reg.proc.poll() is None and __import__("time").time() < deadline:
            __import__("time").sleep(0.25)
        assert reg.proc.poll() is not None, "process must exit instead of listening"
        text = reg.log_text()
        assert expect_text in text, f"expected {expect_text!r} in log; tail:\n{text[-600:]}"
        assert port_closed(port), "storage pre-check runs before any port is bound"
        assert "Uvicorn running" not in text and "Application startup complete" not in text

    # 1. a literal password is rejected and the error names the profile file
    base = json.loads(valid)
    reg.stop()
    profile.write_text(json.dumps({**base, "password": "literal-secret"}))
    relaunch("Unsupported or literal-secret field in db/postgresql.json")

    # 2. the named secret reference is resolved from the environment; absent -> startup fails
    profile.write_text(valid)
    assert base.get("password_env"), base
    reg.drop_env = tuple({*reg.drop_env, base["password_env"], "DB_PASSWORD", "REGISTRY_POSTGRESQL_PASSWORD", "POSTGRES_PASSWORD"})
    try:
        relaunch(f"{base['password_env']} is not set")
    finally:
        reg.drop_env = tuple(k for k in reg.drop_env if k not in {base["password_env"], "DB_PASSWORD", "REGISTRY_POSTGRESQL_PASSWORD", "POSTGRES_PASSWORD"})

    # 3. unknown fields are not ignored
    profile.write_text(json.dumps({**base, "sslmode": "require"}))
    relaunch("Unsupported or literal-secret field in db/postgresql.json")

    # 4. the restored profile starts and serves
    profile.write_text(valid)
    reg.stop()
    reg._launch("profile", expect_up=True)
    assert requests.get(reg.url("/health"), timeout=5).json() == {"status": "ok"}
