"""Orchestrated Q&A: one streamed answer, one buffered answer, and the trace they leave.

The cases ask an already published retrieval workflow that is present in the
environment — the suite never publishes or edits it, so no shared state moves.
Answers come from the deployed model; the assertions are on the protocol, not on
the wording, because wording is the model's business.
"""
from __future__ import annotations

import json
import uuid

import pytest

from ks_client import expect, pluck_rows

pytestmark = [pytest.mark.p1, pytest.mark.feature('chat'),
              pytest.mark.components('postgresql;opensearch'), pytest.mark.execution('full')]

# Short on purpose: the buffered path sits behind the bundled nginx, whose 60 s read
# timeout turns a long generation into a 504. The case verifies the protocol, so a
# one-word question keeps the runtime bounded and the verdict about the code.
QUESTION = '你好'


def _query_body(workflow_id: str, *, stream: bool) -> dict:
    return {
        'question': QUESTION,
        'workflow_id': workflow_id,
        'conversation_id': uuid.uuid4().hex,
        'stream': stream,
        'include_retrieval': True,
    }


def _sse_events(ks, body: dict) -> list[tuple[str, dict]]:
    """Collect ``(event, payload)`` pairs from the streamed answer."""
    events: list[tuple[str, dict]] = []
    with ks.client.stream('POST', ks.url('/query'), json=body, timeout=300.0) as response:
        # A streamed response cannot be inspected via ``expect`` (it would try to read the
        # body); the status and headers have to be checked before iterating.
        assert response.status_code == 200, (
            f'POST /query (stream) -> {response.status_code}: {response.read()[:400]!r}')
        content_type = response.headers.get('content-type', '')
        assert 'text/event-stream' in content_type, f'流式响应头不对: {content_type}'
        name = 'message'
        for line in response.iter_lines():
            if not line:
                continue
            if line.startswith('event:'):
                name = line.split(':', 1)[1].strip()
            elif line.startswith('data:'):
                payload = json.loads(line.split(':', 1)[1].strip() or '{}')
                events.append((name, payload))
                name = 'message'
    return events


def test_streamed_answer(ks, published_flow):
    """chat-001: the streamed path emits retrieval evidence, tokens and a done frame."""
    workflow_id = published_flow
    events = _sse_events(ks, _query_body(workflow_id, stream=True))

    assert events, '流式响应没有任何事件'
    names = [name for name, _ in events]
    assert 'error' not in names, f'流里出现 error 事件: {[e for n, e in events if n == "error"]}'
    assert names[-1] == 'done', f'最后一帧应为 done，实际 {names[-1]}'
    assert 'token' in names, f'没有任何 token 帧: {names}'

    answer = ''.join(payload.get('content', '') for name, payload in events if name == 'token')
    assert answer.strip(), '拼接后的答案为空'

    conversation_ids = {payload.get('conversation_id') for _, payload in events}
    assert len(conversation_ids) == 1, f'同一轮流里 conversation_id 应始终一致: {conversation_ids}'

    if 'retrieval' in names:
        evidence = next(payload for name, payload in events if name == 'retrieval')
        assert evidence.get('conversation_id') in conversation_ids
        body = evidence.get('evidence') or {}
        assert 'items' in body and isinstance(body['items'], list), f'retrieval 帧应带 items: {body}'
        assert 'timings' in body and 'retrievalMs' in body['timings'], (
            f'retrieval 帧应带阶段耗时: {body}')


def test_buffered_answer_with_retrieval_evidence(ks, published_flow):
    """chat-002: the non-streamed path returns one JSON answer and its evidence."""
    workflow_id = published_flow
    conversation_id = uuid.uuid4().hex
    body = {**_query_body(workflow_id, stream=False), 'conversation_id': conversation_id}

    answer = expect(ks.post('/query', json=body, timeout=300.0), 200).json()
    assert answer.get('conversation_id') == conversation_id, (
        f'响应应回显本次 conversation_id: {answer}')
    assert str(answer.get('answer') or '').strip(), f'答案为空: {answer}'
    assert 'retrieval' in answer, f'include_retrieval=true 时应返回检索依据: {sorted(answer)}'


def test_query_trace_recorded_for_the_conversation(ks, published_flow):
    """chat-003: the answer leaves one queryable trace with a terminal status."""
    workflow_id = published_flow
    conversation_id = uuid.uuid4().hex
    expect(ks.post('/query', json={**_query_body(workflow_id, stream=False),
                                   'conversation_id': conversation_id}, timeout=300.0), 200)

    page = expect(ks.get('/query-traces', params={'conversationId': conversation_id,
                                                 'page': 1, 'size': 10}), 200).json()
    rows = pluck_rows(page)
    assert len(rows) == 1, f'本轮问答应留下 1 条轨迹，实际 {len(rows)}: {page}'
    trace = rows[0]
    assert trace['conversationId'] == conversation_id
    assert trace['workflowId'] == workflow_id
    assert str(trace.get('status', '')).lower() in ('ok', 'success', 'failed', 'error'), (
        f'轨迹应处于终态: {trace.get("status")}')

    detail = expect(ks.get(f"/query-traces/{trace['id']}"), 200).json()
    assert detail['id'] == trace['id']
    # The record is flat, one column per stage: understanding -> retrieval -> rerank -> generate.
    for field in ('understandingMs', 'retrievalMs', 'totalMs'):
        assert isinstance(detail.get(field), (int, float)), f'轨迹应记录 {field}: {sorted(detail)}'
    assert detail['totalMs'] >= detail['retrievalMs'] > 0, f'总耗时应覆盖检索耗时: {detail}'
    # ``generateMs`` / ``firstTokenMs`` are only filled on the streamed path; a buffered
    # record legitimately carries them as null, so the field must exist but may be empty.
    for field in ('generateMs', 'firstTokenMs'):
        assert field in detail, f'轨迹缺少字段 {field}: {sorted(detail)}'
    assert detail.get('answerLen', 0) > 0, f'轨迹应记录答案长度: {detail.get("answerLen")}'
    assert detail.get('isStream') is False, f'本轮为缓冲式问答: {detail.get("isStream")}'

    stats = expect(ks.get('/query-traces/stats', params={'workflowId': workflow_id,
                                                        'bucket': 'day'}), 200).json()
    assert isinstance(stats, dict) and stats, f'统计接口应返回聚合结果: {stats}'
