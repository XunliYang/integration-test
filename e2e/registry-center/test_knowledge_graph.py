"""FIT-registry-center-knowledge-graph-001..007: the embedded graph API.

Every case creates its own elements and removes them on teardown. The graph
operator is the static Bearer credential's identity, listed in
knowledge_graph.allowed.owners; the service answers 404 for the whole router
while the switch is off, which is the shipped default.
"""
import pytest

from conftest import OPERATOR

KG = "/rest/v1/registry-center/knowledge-graph"
@pytest.fixture
def graph(neo4j, registry_factory, graph_operator_launcher):
    """A registry with the graph API enabled against the process-level Neo4j.

    The guard lists operators by identity; the operator is the harness Bearer
    credential, resolved by the authentication plugin the launcher mounts.
    """

    def make(name):
        return registry_factory(name, knowledge_graph=True, neo4j_uri=neo4j["uri"], launcher=graph_operator_launcher,
                                extra_conf={"knowledge_graph.allowed.owners": OPERATOR})
    return make


def _node(reg, labels, props, expect=201):
    r = reg.post(f"{KG}/nodes", json={"labels": labels, "properties": props}, expect=expect)
    return r.json()["data"]


def _rel(reg, start, end, rel_type="DEPENDS_ON", props=None):
    body = {"type": rel_type, "startNodeId": start, "endNodeId": end}
    if props is not None:
        body["properties"] = props
    return reg.post(f"{KG}/relationships", json=body, expect=201).json()["data"]


def _graph_ids(reg, label):
    r = reg.get(f"{KG}/graph", params={"limit": 1000}, expect=200)
    body = r.json()
    return ([n for n in body["data"]["nodes"] if label in n["labels"]],
            body["data"]["relationships"], body)


# ---------------------------------------------------------------------------
def test_knowledge_graph_001_node_is_created_read_and_updated(graph):
    """[FIT-registry-center-knowledge-graph-001] Knowledge graph node is created, read and updated (P0)"""
    reg = graph("kg1")
    r = reg.post(f"{KG}/nodes", json={"labels": ["Agent"], "properties": {"name": "kg-node-a", "domain": "ran"}})
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["success"] is True, body
    d = body["data"]
    assert d["labels"] == ["Agent"] and d["properties"]["name"] == "kg-node-a", d

    g = reg.get(f"{KG}/nodes/{d['id']}", expect=200).json()
    assert g["data"]["id"] == d["id"] and g["data"]["properties"] == {"name": "kg-node-a", "domain": "ran"}, g

    u = reg.put(f"{KG}/nodes/{d['id']}", json={"properties": {"domain": "core"}}, expect=200).json()
    assert u["data"]["properties"] == {"name": "kg-node-a", "domain": "core"}, u

    reg.delete(f"{KG}/nodes/{d['id']}", expect=204)
    r = reg.get(f"{KG}/nodes/{d['id']}")
    assert r.status_code == 404 and "Node not found" in r.text, (r.status_code, r.text)


def test_knowledge_graph_002_relation_is_created_and_read(graph):
    """[FIT-registry-center-knowledge-graph-002] Relation between two nodes is created and read (P0)"""
    reg = graph("kg2")
    src = _node(reg, ["KgRel"], {"name": "kg-src"})
    dst = _node(reg, ["KgRel"], {"name": "kg-dst"})
    assert src["id"] != dst["id"]

    rel = _rel(reg, src["id"], dst["id"], props={"weight": 1})
    assert rel["type"] == "DEPENDS_ON" and rel["startNodeId"] == src["id"] and rel["endNodeId"] == dst["id"], rel
    assert rel["properties"]["weight"] == 1, rel

    got = reg.get(f"{KG}/relationships/{rel['id']}", expect=200).json()["data"]
    for k in ("id", "type", "startNodeId", "endNodeId", "properties"):
        assert got[k] == rel[k], (k, got, rel)

    reg.delete(f"{KG}/relationships/{rel['id']}", expect=204)
    for n in (src, dst):
        reg.delete(f"{KG}/nodes/{n['id']}", params={"force": "true"}, expect=204)
    assert reg.get(f"{KG}/nodes/{src['id']}").status_code == 404
    assert reg.get(f"{KG}/nodes/{dst['id']}").status_code == 404


def test_knowledge_graph_003_graph_view_returns_the_render_contract(graph):
    """[FIT-registry-center-knowledge-graph-003] Graph view endpoint returns the render contract (P1)"""
    reg = graph("kg3")
    a = _node(reg, ["KgView"], {"name": "view-a"})
    b = _node(reg, ["KgView"], {"name": "view-b"})
    rel = _rel(reg, a["id"], b["id"], props={"weight": 2})

    nodes, rels, body = _graph_ids(reg, "KgView")
    assert body["success"] is True, body.keys()
    ids = [n["id"] for n in nodes]
    assert sorted(ids) == sorted([a["id"], b["id"]]), ids
    assert all({"id", "labels", "properties"} <= set(n) for n in nodes)
    mine = [r_ for r_ in rels if r_["id"] == rel["id"]]
    assert len(mine) == 1 and {"id", "type", "startNodeId", "endNodeId", "properties"} <= set(mine[0]), rels
    assert mine[0]["startNodeId"] in ids and mine[0]["endNodeId"] in ids

    reg.delete(f"{KG}/relationships/{rel['id']}", expect=204)
    for n in (a, b):
        reg.delete(f"{KG}/nodes/{n['id']}", params={"force": "true"}, expect=204)
    assert [n for n in reg.get(f"{KG}/graph", params={"limit": 1000}, expect=200).json()["data"]["nodes"]
            if "KgView" in n["labels"]] == []


def test_knowledge_graph_004_bulk_load_is_exportable_with_a_label_filter(neo4j, graph):
    """[FIT-registry-center-knowledge-graph-004] Bulk graph load is exportable with a label filter (P1)"""
    if not neo4j["apoc_available"]:
        pytest.skip("the APOC core jar is not installed beside the Neo4j server")
    # The bulk routes call apoc.create.addLabels, so they need the plugin.
    neo4j["reload"](with_apoc=True)
    try:
        reg = graph("kg4")
        nodes = [{"labels": ["KgBulk"], "properties": {"name": f"bulk-{i}"}} for i in range(3)]
        r = reg.post(f"{KG}/bulk/nodes", json={"nodes": nodes}, expect=201)
        created = r.json()
        assert created["success"] is True and created["count"] == 3, created
        ids = [d["id"] for d in created["data"]]

        rels = [{"type": "DEPENDS_ON", "startNodeId": ids[0], "endNodeId": ids[1]},
                {"type": "DEPENDS_ON", "startNodeId": ids[1], "endNodeId": ids[2]}]
        r = reg.post(f"{KG}/bulk/relationships", json={"relationships": rels}, expect=201)
        assert r.json()["count"] == 2, r.text

        out = reg.get(f"{KG}/export", params={"filter": "label:KgBulk", "format": "json"}, expect=200).json()
        assert out["success"] is True and out["metadata"]["format"] == "json", out["metadata"]
        assert (out["metadata"]["nodeCount"], out["metadata"]["relationshipCount"]) == (3, 2), out["metadata"]
        assert sorted(n["properties"]["name"] for n in out["data"]["nodes"]) == ["bulk-0", "bulk-1", "bulk-2"]
        assert len(out["data"]["relationships"]) == 2, out["data"]["relationships"]

        for i in ids:
            reg.delete(f"{KG}/nodes/{i}", params={"force": "true"}, expect=204)
        out = reg.get(f"{KG}/export", params={"filter": "label:KgBulk", "format": "json"}, expect=200).json()
        assert out["data"]["nodes"] == [] and out["data"]["relationships"] == [], out["data"]
    finally:
        neo4j["reload"](with_apoc=False)


def test_knowledge_graph_004b_bulk_nodes_without_apoc_is_an_undocumented_500(neo4j, graph):
    """[FIT-registry-center-knowledge-graph-004b] Bulk create on a stock Neo4j server (defect record)

    /bulk/nodes issues ``CALL apoc.create.addLabels``; the APOC plugin is not
    mentioned by any deployment file in the repository and is not part of the
    stock server distribution. Without it the route answers a bare
    "Internal Server Error" (no log line, no hint), where the single-node
    route on the same server succeeds. The expected result below is what an
    operator can act on: either the route works on a documented server, or the
    dependency is reported as an explicit, diagnosable condition.
    """
    if not neo4j["apoc_available"]:
        pytest.skip("the APOC core jar is not installed beside the Neo4j server")
    neo4j["reload"](with_apoc=False)
    try:
        reg = graph("kg4b")
        _node(reg, ["KgNoApoc"], {"name": "single"})  # the single-node route needs no plugin
        r = reg.post(f"{KG}/bulk/nodes", json={"nodes": [{"labels": ["KgNoApoc"], "properties": {"name": "bulk"}}]})
        assert r.status_code == 201, (r.status_code, r.text)
    finally:
        neo4j["reload"](with_apoc=True)  # leaves the plugin in place for the next case, then restored by 004's finally
        neo4j["reload"](with_apoc=False)


def test_knowledge_graph_005_node_with_relations_needs_force(graph):
    """[FIT-registry-center-knowledge-graph-005] Node with relations needs force to delete (P2)"""
    reg = graph("kg5")
    src = _node(reg, ["KgDel"], {"name": "kg-del-src"})
    dst = _node(reg, ["KgDel"], {"name": "kg-del-dst"})
    rel = _rel(reg, src["id"], dst["id"])

    r = reg.delete(f"{KG}/nodes/{src['id']}")
    assert r.status_code == 409 and "Cannot delete node with relationships. Use force=true." in r.text, (r.status_code, r.text)
    assert reg.get(f"{KG}/nodes/{src['id']}", expect=200).status_code == 200
    assert reg.get(f"{KG}/relationships/{rel['id']}", expect=200).status_code == 200

    reg.delete(f"{KG}/nodes/{src['id']}", params={"force": "true"}, expect=204)
    assert reg.get(f"{KG}/relationships/{rel['id']}").status_code == 404
    reg.delete(f"{KG}/nodes/{dst['id']}", expect=204)
    assert reg.get(f"{KG}/nodes/{dst['id']}").status_code == 404
    assert [n for n in reg.get(f"{KG}/graph", params={"limit": 1000}, expect=200).json()["data"]["nodes"]
            if "KgDel" in n["labels"]] == []


def test_knowledge_graph_006_api_answers_404_while_disabled(registry_factory):
    """[FIT-registry-center-knowledge-graph-006] Knowledge graph API answers 404 while disabled (P2)"""
    reg = registry_factory("kg6", knowledge_graph=False)
    for method, path, body in (("GET", f"{KG}/nodes", None), ("POST", f"{KG}/nodes", {"labels": ["X"], "properties": {}}),
                               ("GET", f"{KG}/graph", None)):
        r = reg.request(method, path, json=body)
        assert r.status_code == 404 and "Knowledge graph API is disabled" in r.text, (method, path, r.status_code, r.text)
    assert (reg.workdir / "etc" / "conf" / "server.conf").read_text(encoding="utf-8").count(
        "knowledge_graph.enabled=false") >= 1


def test_knowledge_graph_007_graph_traversal_route_is_absent(graph):
    """[FIT-registry-center-knowledge-graph-007] Graph-traversal retrieval route is absent today (P2)"""
    reg = graph("kg7")
    a = _node(reg, ["KgTrav"], {"name": "trav-a"})
    b = _node(reg, ["KgTrav"], {"name": "trav-b"})
    rel = _rel(reg, a["id"], b["id"])

    r = reg.get(f"{KG}/nodes/{a['id']}/neighbors")
    assert r.status_code == 404 and r.json() == {"detail": "Not Found"}, (r.status_code, r.text)
    r = reg.post(f"{KG}/traverse", json={})
    assert r.status_code == 404 and r.json() == {"detail": "Not Found"}, (r.status_code, r.text)
    reg.get(f"{KG}/graph", params={"limit": 1000}, expect=200)

    for n in (a, b):
        reg.delete(f"{KG}/nodes/{n['id']}", params={"force": "true"}, expect=204)
