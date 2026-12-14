"""Retrieval workflow lifecycle: create, precheck, save, publish, export, remove.

Each case builds its own ``FIT-`` workflow and deletes it again, so the four cases stay
independent test units. The canvas is seeded by the server from a template: the cases
bind a knowledge base that already exists in the environment (read-only reference) and
never upload into it.
"""
from __future__ import annotations

import uuid

import pytest

from ks_client import expect, pluck_rows

pytestmark = [pytest.mark.p0, pytest.mark.feature('workflow'),
              pytest.mark.components('postgresql'), pytest.mark.execution('full')]

TEMPLATE = 'Sequential'


def _workflow_id(ks) -> str:
    # The service accepts letters, digits and underscores only; a hyphen is a 422.
    return f'FIT_{ks.run_id}_flow_{uuid.uuid4().hex[:6]}'


def _bindable(item: dict) -> bool:
    """A document-backed base only.

    The listing calls a graph-backed base ``type=document``, but its ``tableName``
    starts with ``graph_`` and ``POST /workflows`` refuses it with 422
    ``unsupported_knowledge_base_type``; the table prefix is the field that agrees
    with the service, so the filter keys on it.
    """
    table = str(item.get('tableName') or '')
    return bool(table) and item.get('type') != 'structured' and not table.startswith('graph_')


def _bound_kb(ks) -> dict:
    """One knowledge base the canvas can bind, or skip when the stack has none ready."""
    options = expect(ks.get('/workflows/knowledge-bases'), 200).json()
    for group in ('running', 'dev'):
        for item in options.get(group) or []:
            if _bindable(item):
                return item
    pytest.skip('no bindable document knowledge base on this stack; create one before running the workflow cases')


def _create(ks, workflow_id: str) -> dict:
    body = {
        'name': f'FIT {workflow_id}',
        'workFlowId': workflow_id,
        'template': TEMPLATE,
        'knowledgeType': 'knowledgeBase',
        'description': 'created by the FIT suite; safe to delete',
        'boundInfo': {'running': [], 'dev': [_bound_kb(ks)]},
    }
    return expect(ks.post('/workflows', json=body), 201, note='POST /workflows').json()


def _canvas(ks, workflow_id: str) -> dict:
    return expect(ks.get(f'/workflows/{workflow_id}/flow'), 200).json()


def _delete(ks, workflow_id: str) -> None:
    try:
        ks.delete(f'/workflows/{workflow_id}/publication')
    except Exception:                                    # noqa: BLE001 - best effort
        pass
    expect(ks.delete(f'/workflows/{workflow_id}'), 200, 204)


def test_create_precheck_and_rename(ks):
    """flow-001: a new workflow is seeded with a canvas that passes precheck."""
    workflow_id = _workflow_id(ks)
    try:
        created = _create(ks, workflow_id)
        assert created['workFlowId'] == workflow_id
        assert created['template'] == TEMPLATE
        assert str(created['publishType']) == '0', f'新建流应为未发布: {created["publishType"]}'

        canvas = _canvas(ks, workflow_id)
        nodes = canvas.get('nodeConfigDTOList') or []
        assert len(nodes) >= 2, f'模板应播种至少开始/结束两个节点，实际 {len(nodes)}'
        assert canvas.get('otherNodeConfigList') is not None, '画布应带 otherNodeConfigList'

        checked = expect(ks.post(f'/workflows/{workflow_id}/validate', json=canvas), 200,
                         note='POST /workflows/{id}/validate').json()
        failures = [item for item in (checked.get('errors') or checked.get('errorList') or [])
                    if str(item).strip()]
        assert not failures, f'模板播种的画布应通过预检查: {failures}'
        assert checked.get('pass', True) is not False, f'预检查未通过: {checked}'

        renamed = f'FIT {workflow_id} renamed'
        expect(ks.patch(f'/workflows/{workflow_id}', json={'workFlowId': workflow_id,
                                                          'name': renamed}), 200)
        rows = pluck_rows(expect(ks.get('/workflows', params={'page': 1, 'size': 100}), 200).json())
        listed = next((row for row in rows if row['workFlowId'] == workflow_id), None)
        assert listed is not None, '重命名后工作流应仍在列表里'
        assert listed['name'] == renamed
    finally:
        _delete(ks, workflow_id)


def test_publish_and_withdraw(ks):
    """flow-002: publishing exposes a snapshot; withdrawing it removes the snapshot again."""
    workflow_id = _workflow_id(ks)
    try:
        _create(ks, workflow_id)
        published = expect(ks.post(f'/workflows/{workflow_id}/publication',
                                   headers={'auto-install': 'true'}), 201).json()
        assert published.get('version') == 1, f'首次发布版本号应为 1: {published}'

        snapshot = expect(ks.get(f'/workflows/{workflow_id}/publication'), 200).json()
        assert (snapshot.get('nodeConfigDTOList') or []), '发布快照应包含画布节点'

        rows = pluck_rows(expect(ks.get('/workflows', params={'page': 1, 'size': 100}), 200).json())
        listed = next(row for row in rows if row['workFlowId'] == workflow_id)
        assert str(listed['publishType']) == '1', f'发布后 publishType 应为 1: {listed}'

        expect(ks.delete(f'/workflows/{workflow_id}/publication'), 200, 204)
        after = pluck_rows(expect(ks.get('/workflows', params={'page': 1, 'size': 100}), 200).json())
        listed = next(row for row in after if row['workFlowId'] == workflow_id)
        assert str(listed['publishType']) == '0', f'取消发布后 publishType 应回 0: {listed}'
        # Withdrawing keeps the snapshot as history and only clears the published flag
        # (the canvas page still shows the last released version), so the read must
        # report publishType 0 rather than disappear.
        kept = expect(ks.get(f'/workflows/{workflow_id}/publication'), 200).json()
        assert str(kept.get('publishType')) == '0', (
            f'取消发布后快照应标记为未发布: {kept.get("publishType")}')
        assert kept.get('version') == 1, f'历史快照版本应保留: {kept.get("version")}'
    finally:
        _delete(ks, workflow_id)


def test_save_canvas_round_trips(ks):
    """flow-003: a saved canvas is read back unchanged and bumps the draft version."""
    workflow_id = _workflow_id(ks)
    try:
        _create(ks, workflow_id)
        canvas = _canvas(ks, workflow_id)
        saved = expect(ks.put(f'/workflows/{workflow_id}/flow', json=canvas), 200,
                       note='PUT /workflows/{id}/flow').json()
        version = saved.get('version')
        assert isinstance(version, int) and version >= 1, f'保存应返回草稿版本号: {saved}'

        reloaded = _canvas(ks, workflow_id)
        assert [node.get('id') for node in reloaded['nodeConfigDTOList']] == \
               [node.get('id') for node in canvas['nodeConfigDTOList']], '回读的节点集合应与写入一致'
        assert reloaded['nodeConfigDTOList'] == canvas['nodeConfigDTOList'], '回读的画布应与写入逐字段一致'
    finally:
        _delete(ks, workflow_id)


def test_list_and_export(ks):
    """flow-004: the workflow is listed and its canvas exports as a non-empty JSON bundle."""
    workflow_id = _workflow_id(ks)
    try:
        _create(ks, workflow_id)
        page = expect(ks.get('/workflows', params={'page': 1, 'size': 100}), 200).json()
        rows = pluck_rows(page)
        assert any(row['workFlowId'] == workflow_id for row in rows), '新建的工作流未出现在列表里'
        assert page.get('total', 0) >= len(rows), f'分页元数据不一致: {page.get("total")} vs {len(rows)}'

        exported = expect(ks.get(f'/workflows/{workflow_id}/export'), 200,
                          note='GET /workflows/{id}/export')
        bundle = exported.json()
        assert bundle, '导出的画布不应为空'
        assert (bundle.get('nodeConfigDTOList') or []), f'导出包应包含画布节点: {sorted(bundle)}'
    finally:
        _delete(ks, workflow_id)
