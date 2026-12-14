"""Model registry: create, read back, probe and remove one owned record.

Every model this module creates is an ``FIT-`` record on an unreachable endpoint:
creation validates the payload shape only, so the suite never has to reach a real
inference service. The record is removed again by ``DELETE /models/{id}`` — the
endpoint the management page uses — so the registry is left as it was found.
"""
from __future__ import annotations

import uuid

import pytest

from ks_client import expect, pluck_rows

pytestmark = [pytest.mark.p1, pytest.mark.feature('models'),
              pytest.mark.components('postgresql'), pytest.mark.execution('smoke')]


def _owned_model_name(run_id: str) -> str:
    return f'FIT-{run_id}-model-{uuid.uuid4().hex[:6]}'


def _record(ks, name: str) -> dict:
    """Return the registry row for ``name`` or fail with the current listing."""
    rows = pluck_rows(expect(ks.get('/models', params={'size': 200}), 200).json())
    for row in rows:
        if row.get('modelName') == name:
            return row
    raise AssertionError(f'{name} is not listed by GET /models')


def _create(ks, name: str) -> dict:
    payload = {
        'modelKind': 'llm',
        'modelName': name,
        'displayName': name,
        'apiModel': 'fit-probe',
        'baseUrl': 'https://fit.invalid/v1',
        'apiKey': 'fit-not-a-real-key',
        'timeout': 5,
        'remark': 'created by the FIT suite; safe to delete',
    }
    created = expect(ks.post('/models', json=payload), 201).json()
    model_id = created.get('modelId')
    assert model_id, f'创建响应里没有 modelId: {created}'
    return created


def test_create_read_and_remove_a_model(ks):
    """model-001: one owned row round-trips through the registry and is removed again."""
    name = _owned_model_name(ks.run_id)
    created = _create(ks, name)
    model_id = created['modelId']
    try:
        row = _record(ks, name)
        assert row['modelId'] == model_id

        detail = expect(ks.get(f'/models/{model_id}'), 200).json()
        assert detail['modelName'] == name
        assert detail['modelKind'] == 'llm'
        assert detail['baseUrl'] == 'https://fit.invalid/v1'
        # The key never leaves the server in clear text: the read path returns a mask.
        assert detail.get('apiKey') in ('', None), '读路径不应返回明文 apiKey'
        assert detail.get('apiKeyMasked') not in (None, ''), '读路径应返回脱敏后的 apiKey'
        assert name not in str(detail.get('apiKeyMasked')), '脱敏值里不应包含明文'

        # A second row with the same name and kind is a business error, not a silent
        # overwrite: the registry keeps model names unique per kind.
        duplicate = ks.post('/models', json={
            'modelKind': 'llm', 'modelName': name, 'baseUrl': 'https://fit.invalid/v1',
            'apiKey': 'fit-not-a-real-key',
        })
        assert duplicate.status_code == 409 or duplicate.status_code == 422, (
            f'重名应被拒绝，实际 {duplicate.status_code}: {duplicate.text[:200]}')
    finally:
        expect(ks.delete(f'/models/{model_id}'), 200)

    after = pluck_rows(expect(ks.get('/models', params={'size': 200}), 200).json())
    assert all(row.get('modelId') != model_id for row in after), '删除后仍能在列表里找到该模型'


def test_probe_a_model_and_toggle_its_flags(ks):
    """model-002/model-003: probe an unreachable endpoint, then disable and re-enable the row.

    The probe is expected to report failure — the record points at ``fit.invalid``.
    What matters is that the endpoint answers with a verdict instead of hanging or
    returning 500, and that ``enabled`` round-trips without touching any other row.
    """
    name = _owned_model_name(ks.run_id)
    model_id = _create(ks, name)['modelId']
    try:
        probe = expect(ks.post(f'/models/{model_id}/test', json={}), 200).json()
        # The endpoint is unreachable on purpose: the probe must report a verdict, with
        # the failing path and a measured latency, instead of hanging or returning 500.
        assert probe.get('ok') is False, f'不可达端点不应探测成功: {probe}'
        assert probe.get('chatOk') is False, f'chat 探测不应成功: {probe}'
        assert '/chat/completions' in str(probe.get('chatError') or probe.get('message')), (
            f'失败原因应指出具体端点: {probe}')
        assert isinstance(probe.get('latencyMs'), int) and probe['latencyMs'] >= 0, (
            f'探测应回报耗时: {probe}')

        expect(ks.put(f'/models/{model_id}', json={'enabled': False}), 200)
        assert expect(ks.get(f'/models/{model_id}'), 200).json()['enabled'] is False
        # A disabled row is still listed — it is off, not gone.
        assert _record(ks, name)['modelId'] == model_id

        expect(ks.put(f'/models/{model_id}', json={'enabled': True}), 200)
        assert expect(ks.get(f'/models/{model_id}'), 200).json()['enabled'] is True
    finally:
        expect(ks.delete(f'/models/{model_id}'), 200)
