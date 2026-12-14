"""Ontology (graph schema) lifecycle: define, read back, extend and remove one schema.

The schema lives in its own table and needs no knowledge base, so this case stays a
single executable unit: it creates a ``FIT-`` ontology, checks what the service returns,
adds one entity, then deletes the schema and asserts it is gone from the listing.

Building a knowledge base *from* an ontology is the extraction case (graph-002), which
needs a generation endpoint and several minutes per run and therefore runs on its own
stack.
"""
from __future__ import annotations

import json
import os
import time
import uuid

import pytest

from ks_client import expect, pluck_rows

pytestmark = [pytest.mark.feature('graph'), pytest.mark.components('postgresql'),
              pytest.mark.execution('full')]


def _schema_name(ks) -> str:
    # Names accept letters, digits, underscores and Chinese characters.
    return f'FIT_{ks.run_id}_schema_{uuid.uuid4().hex[:6]}'


def _schema_body(schema_id: str, name: str) -> dict:
    return {
        'schema_id': schema_id,
        'schema_name': name,
        'schema_desc': 'created by the FIT suite; safe to delete',
        'entities': [
            {
                'entity_type': 'Person',
                'entity_desc': 'a natural person',
                'properties': [
                    {'name': 'personId', 'type': 'STRING', 'desc': 'primary key',
                     'is_primary': True},
                    {'name': 'personName', 'type': 'STRING', 'desc': 'display name',
                     'is_primary': False},
                ],
            },
            {
                'entity_type': 'Company',
                'entity_desc': 'an organisation',
                'properties': [
                    {'name': 'companyId', 'type': 'STRING', 'desc': 'primary key',
                     'is_primary': True},
                ],
            },
        ],
        'edges': [
            {
                'edge_type': 'WorksAt',
                'edge_desc': 'employment',
                'source_entity': 'Person',
                'target_entity': 'Company',
                'properties': [
                    {'name': 'since', 'type': 'STRING', 'desc': 'start date'},
                ],
            },
        ],
    }


def _find(ks, schema_id: str) -> dict | None:
    rows = pluck_rows(expect(ks.get('/graph-schemas'), 200).json())
    for row in rows:
        row_id = row.get('schema_id') or row.get('schemaId') or row.get('id')
        if row_id == schema_id:
            return row
    return None


@pytest.mark.p0
def test_ontology_lifecycle(ks):
    """graph-001: an ontology round-trips through the schema API and is removed again."""
    schema_id = str(uuid.uuid4())
    name = _schema_name(ks)
    created = expect(ks.post('/graph-schemas', json=_schema_body(schema_id, name)), 201,
                     note='POST /graph-schemas').json()
    assert created.get('schema_name') == name, f'创建响应应回显本体名称: {created}'
    try:
        listed = _find(ks, schema_id)
        assert listed is not None, '新建的本体未出现在列表里'

        detail = expect(ks.get(f'/graph-schemas/{schema_id}'), 200).json()
        assert detail.get('schema_name') == name
        assert [entity['entity_type'] for entity in detail['entities']] == ['Person', 'Company']
        person = detail['entities'][0]
        assert [prop['name'] for prop in person['properties']] == ['personId', 'personName']
        assert [prop.get('is_primary') for prop in person['properties']] == [True, False], (
            f'主键标记应原样返回: {person["properties"]}')
        assert len(detail['edges']) == 1
        edge = detail['edges'][0]
        assert (edge['edge_type'], edge['source_entity'], edge['target_entity']) == \
               ('WorksAt', 'Person', 'Company')

        # Extend the ontology: one more entity, referenced by a new edge.
        extended = _schema_body(schema_id, name)
        extended['entities'].append({
            'entity_type': 'City',
            'entity_desc': 'a city',
            'properties': [{'name': 'cityId', 'type': 'STRING', 'desc': 'primary key',
                            'is_primary': True}],
        })
        extended['edges'].append({
            'edge_type': 'LocatedIn',
            'edge_desc': 'location',
            'source_entity': 'Company',
            'target_entity': 'City',
            'properties': [],
        })
        expect(ks.patch(f'/graph-schemas/{schema_id}', json=extended), 200,
               note='PATCH /graph-schemas/{id}')
        reloaded = expect(ks.get(f'/graph-schemas/{schema_id}'), 200).json()
        assert sorted(entity['entity_type'] for entity in reloaded['entities']) == \
               ['City', 'Company', 'Person']
        assert sorted(edge['edge_type'] for edge in reloaded['edges']) == ['LocatedIn', 'WorksAt']
    finally:
        expect(ks.delete(f'/graph-schemas/{schema_id}'), 200, 204)

    assert _find(ks, schema_id) is None, '删除后本体仍出现在列表里'
    missing = ks.get(f'/graph-schemas/{schema_id}')
    assert missing.status_code in (404, 400), (
        f'已删除的本体不应还能读到，实际 {missing.status_code}: {missing.text[:200]}')


# ----------------------------------------------------------------------
# Graph knowledge base: extraction, query and edit, export and import
# ----------------------------------------------------------------------

GRAPH_BUILDING = {0, 1, 2, 3, 4}          # 0 is the seed state right after creation
GRAPH_SUCCESS = 5
GRAPH_FAILED = {101, 103, 104}

GRAPH_TEXT = (
    '张伟是华为技术有限公司的工程师，常驻深圳。\n'
    '李娜在腾讯科技（深圳）有限公司工作，负责产品设计，办公地点在深圳。\n'
    '王强就职于北京字节跳动科技有限公司，所在城市是北京。\n'
)


def _ontology(ks) -> dict:
    """One owned ontology with the three entity types the fixture text mentions."""
    schema_id = str(uuid.uuid4())
    body = _schema_body(schema_id, _schema_name(ks))
    for entity_type, desc in (('Person', 'a natural person'), ('Company', 'an organisation'),
                              ('City', 'a city')):
        if any(entity['entity_type'] == entity_type for entity in body['entities']):
            continue
        body['entities'].append({
            'entity_type': entity_type, 'entity_desc': desc,
            'properties': [{'name': 'name', 'type': 'STRING', 'desc': 'display name',
                            'is_primary': True}],
        })
    for edge_type, source, target in (('LocatedIn', 'Company', 'City'),
                                      ('PersonLocatedIn', 'Person', 'City')):
        body['edges'].append({'edge_type': edge_type, 'edge_desc': f'{source} to {target}',
                              'source_entity': source, 'target_entity': target,
                              'properties': []})
    expect(ks.post('/graph-schemas', json=body), 201, note='POST /graph-schemas')
    return {'id': schema_id, 'name': body['schema_name']}


def _extract(ks, schema_id: str, model: str, tmp_path, operator_id: int = -5) -> dict:
    """Submit an extraction; the service creates the graph knowledge base itself."""
    source = tmp_path / 'fit-graph-source.md'
    source.write_text(GRAPH_TEXT, encoding='utf-8')
    data = {'name': ks.name('graph'), 'description': f'created by {ks.run_id}',
            'props': {'embeddingModel': model}, 'schemaId': schema_id,
            'operatorId': operator_id, 'fileFormat': 'md', 'category': 1}
    with source.open('rb') as handle:
        response = ks.client.post(ks.url('/graph-extractions'),
                                  data={'data': json.dumps(data, ensure_ascii=False)},
                                  files={'file': (source.name, handle, 'text/markdown')},
                                  timeout=180.0)
    expect(response, 202, note='POST /graph-extractions')
    body = response.json() or {}
    kbase_id = body.get('id') or body.get('kbId')
    assert kbase_id, f'抽取受理后应返回知识库 id: {body}'
    return {'id': kbase_id, 'name': data['name'], 'schema': schema_id}


def _graph_status(ks, kbase_id: str) -> dict:
    response = ks.get(f'/knowledge-bases/{kbase_id}')
    assert response.status_code == 200, f'读图谱库失败: {response.status_code} {response.text[:200]}'
    return response.json()


def _wait_graph(ks, kbase_id: str) -> dict:
    """Poll until the graph leaves the building set; no bare sleep beyond the interval."""
    deadline = time.monotonic() + float(os.environ.get('KS_GRAPH_TIMEOUT_S', '300'))
    seen: list = []
    while time.monotonic() < deadline:
        row = _graph_status(ks, kbase_id)
        status = row.get('status')
        if not seen or seen[-1] != status:
            seen.append(status)
        if status not in GRAPH_BUILDING:
            row = dict(row)
            row['statusHistory'] = seen
            return row
        time.sleep(5.0)
    raise AssertionError(f'图谱生成未在超时内结束，状态序列 {seen}')


def _delete_graph(ks, kbase_id: str) -> None:
    """A graph base refuses deletion while it still holds documents: drop them first."""
    for document in pluck_rows(ks.get(f'/knowledge-bases/{kbase_id}/documents',
                                      params={'page': 1, 'size': 100}).json()):
        ks.delete(f"/knowledge-bases/{kbase_id}/documents/{document['id']}")
    expect(ks.delete(f'/knowledge-bases/{kbase_id}'), 200, 204, note='DELETE graph base')


def _usable_graph(ks, tmp_path, model: str) -> dict:
    """Own graph base with extracted content, or skip: extraction needs a generation endpoint."""
    ontology = _ontology(ks)
    graph = _extract(ks, ontology['id'], model, tmp_path)
    try:
        row = _wait_graph(ks, graph['id'])
        if row.get('status') != GRAPH_SUCCESS:
            pytest.skip('图谱抽取在本环境未成功（状态 %s：%s），该用例需要一张生成成功的图谱：'
                        '%s' % (row.get('status'), row.get('failReason'),
                                row.get('statusHistory')))
        return {'graph': graph, 'ontology': ontology, 'row': row}
    except BaseException:
        try:
            _delete_graph(ks, graph['id'])
        finally:
            ks.delete(f"/graph-schemas/{ontology['id']}")
        raise


@pytest.mark.p0
def test_extraction_produces_a_graph_or_a_reason(ks, embedding_model, tmp_path):
    """[FIT-knowledge-service-graph-002] an extraction is accepted, then settles on a graph or on a stated failure."""
    ontology = _ontology(ks)
    graph = _extract(ks, ontology['id'], embedding_model, tmp_path)
    try:
        row = _wait_graph(ks, graph['id'])
        status = row.get('status')
        history = row.get('statusHistory') or []
        assert status not in GRAPH_BUILDING, f'状态仍在构建中: {history}'
        if status == GRAPH_SUCCESS:
            detail = expect(ks.get(f"/knowledge-bases/{graph['id']}/graph"), 200,
                            note='GET /graph').json()
            entities = ((detail.get('schemaInfo') or {}).get('entities')
                        or (detail.get('data') or {}).get('entityNum') or [])
            assert entities, f'成功态图谱应带实体定义或计数: {str(detail)[:300]}'
        else:
            assert status in GRAPH_FAILED, f'未预期的终态: {status}（序列 {history}）'
            fail_reason = str(row.get('failReason') or '').strip()
            assert fail_reason, f'失败态必须给出原因，实际 status={status}: {row}'
    finally:
        try:
            _delete_graph(ks, graph['id'])
        finally:
            expect(ks.delete(f"/graph-schemas/{ontology['id']}"), 200, 204)


@pytest.mark.p1
def test_query_the_graph_and_edit_one_entity(ks, embedding_model, tmp_path):
    """[FIT-knowledge-service-graph-003] a keyword query returns the neighbourhood, and one entity edits in place."""
    created = _usable_graph(ks, tmp_path, embedding_model)
    graph, ontology = created['graph'], created['ontology']
    kb_id = graph['id']
    entity_id = f'FIT_{ks.run_id}_entity'
    try:
        query = {'query_type': 'keyword', 'keyword': '张伟', 'depth': 1, 'limit': 10}
        first = expect(ks.post(f'/knowledge-bases/{kb_id}/graph/query', json=query), 200,
                       note='POST /graph/query').json()
        assert isinstance(first.get('entity_num'), int) and isinstance(first.get('edge_num'), int)
        assert first['entity_num'] >= 1, f'按实体名查询应至少命中一个实体: {str(first)[:300]}'

        created_entity = expect(
            ks.post(f'/knowledge-bases/{kb_id}/graph/entities',
                    json={'entityId': entity_id, 'entityType': 'Person',
                          'properties': {'name': f'FIT person {ks.run_id}'}}),
            201, note='POST /graph/entities').json()
        patched = expect(
            ks.patch(f'/knowledge-bases/{kb_id}/graph/entities/{entity_id}',
                     json={'entityType': 'Person',
                           'properties': {'name': f'FIT person {ks.run_id} renamed'}}),
            200, note='PATCH /graph/entities/{id}')
        assert patched.content, '更新实体应回读更新后的实体'

        after = expect(ks.post(f'/knowledge-bases/{kb_id}/graph/query', json=query), 200).json()
        assert isinstance(created_entity, dict) or created_entity is None
        assert after['entity_num'] >= first['entity_num'], '新增实体后命中数不应减少'
    finally:
        ks.delete(f'/knowledge-bases/{kb_id}/graph/entities/{entity_id}',
                  params={'entityType': 'Person'})
        _delete_graph(ks, kb_id)
        ks.delete(f"/graph-schemas/{ontology['id']}")


@pytest.mark.p1
def test_export_a_graph_and_import_it_again(ks, embedding_model, tmp_path):
    """[FIT-knowledge-service-graph-004] the exported bundle re-imports into a new graph base under the same caller."""
    created = _usable_graph(ks, tmp_path, embedding_model)
    graph, ontology = created['graph'], created['ontology']
    bundle = tmp_path / 'graph-export.zip'
    imported_id = ''
    try:
        export = expect(ks.get(f"/knowledge-bases/{graph['id']}/graph/export"), 200,
                        note='GET /graph/export')
        assert export.content, '导出的图谱包不应为空'
        bundle.write_bytes(export.content)

        before = {row.get('id') for row in
                  pluck_rows(ks.get('/knowledge-bases', params={'type': 'graph', 'page': 1,
                                                                'size': 100}).json())}
        with bundle.open('rb') as handle:
            response = ks.client.post(ks.url('/graph-imports'),
                                      files={'file': (bundle.name, handle, 'application/zip')},
                                      timeout=300.0)
        assert response.status_code in (200, 201, 202), (
            f'导入应被受理，实际 {response.status_code}: {response.text[:300]}')
        after = pluck_rows(ks.get('/knowledge-bases', params={'type': 'graph', 'page': 1,
                                                             'size': 100}).json())
        new_rows = [row for row in after if row.get('id') not in before]
        assert new_rows, '导入后应出现一张新的图谱库'
        imported_id = new_rows[0]['id']
        assert str(new_rows[0].get('name', '')).strip(), f'导入的库应带名称: {new_rows[0]}'
    finally:
        if imported_id:
            _delete_graph(ks, imported_id)
        _delete_graph(ks, graph['id'])
        ks.delete(f"/graph-schemas/{ontology['id']}")
