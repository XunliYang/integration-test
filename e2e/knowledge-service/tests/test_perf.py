"""Concurrency cases: the service must stay correct, not fast, under a burst.

Each case runs a fixed burst of five requests with a thread pool (no bare sleeps, no
external load generator) and asserts the *outcome* the API contract promises for every
request. Latency is recorded in the assertion message, never asserted: a threshold
belongs to the capacity run on a dedicated stack, not to a shared environment.

Shapes: perf-001 five parallel ingestions into one owned base, perf-002 five parallel
chat sessions over an already published workflow, perf-003 five parallel retrieval calls
against one owned base. Everything written here is owned by the run and deleted again.
"""
from __future__ import annotations

import concurrent.futures
import json
import time

import pytest

from ks_client import expect, flatten_hits, pluck_rows

pytestmark = [pytest.mark.p2, pytest.mark.feature('concurrency'),
              pytest.mark.components('postgresql', 'opensearch'),
              pytest.mark.execution('slow')]

BURST = 5


def _run_burst(work, items):
    """Run ``work(item)`` once per item in parallel and return (result, seconds) per call.

    Each call times itself inside its own thread: timing from the collecting loop would
    report ~0 s for every call that finished while an earlier one was still running.
    """
    def timed(item):
        begin = time.monotonic()
        value = work(item)
        return value, round(time.monotonic() - begin, 1)

    started = time.monotonic()
    with concurrent.futures.ThreadPoolExecutor(max_workers=BURST) as pool:
        futures = [pool.submit(timed, item) for item in items]
        results = [future.result(timeout=600) for future in futures]
    return results, round(time.monotonic() - started, 1)


def test_five_parallel_ingestions(ks, kb_factory, embedding_model, fixture_dir):
    """[FIT-knowledge-service-perf-001] Five documents uploaded at once all finish ingestable."""
    base = kb_factory('perf')
    sources = ['sentinel.md', 'plain.txt', 'page.html', 'table.csv', 'table.xlsx'][:BURST]
    for name in sources:
        assert (fixture_dir / name).exists(), f'缺少 fixture: {name}'

    def upload(name: str):
        return ks.upload(base['id'], str(fixture_dir / name))

    results, wall = _run_burst(upload, sources)
    accepted = [body for body, _ in results if isinstance(body, dict)]
    assert len(accepted) == BURST, f'并发上传应全部被受理，实际 {len(accepted)}/{BURST}: {results}'

    documents = []
    for name in sources:
        document = ks.wait_document(base['id'], name)
        documents.append((name, document))
    broken = [(name, doc.get('status'), doc.get('failReason'))
              for name, doc in documents
              if doc.get('status') != 1 or not doc.get('chunkCount')]
    assert not broken, f'并发入库后有文档未就绪: {broken}'
    total_chunks = sum(int(doc.get('chunkCount') or 0) for _, doc in documents)
    assert total_chunks >= BURST, f'五篇文档合计分片过少: {total_chunks}'
    print(f'[perf-001] {BURST} 次并发上传，墙钟 {wall} s，合计 {total_chunks} 个分片')


def test_five_parallel_chat_sessions(ks, published_flow):
    """[FIT-knowledge-service-perf-002] Five streams at once each end with tokens and done."""
    workflow_id = published_flow

    def ask(index: int):
        frames: list = []
        payload = {'question': '你好', 'workflow_id': workflow_id,
                   'conversation_id': f'{ks.run_id}-perf-{index}', 'stream': True,
                   'include_retrieval': True}
        with ks.client.stream('POST', ks.url('/query'), json=payload, timeout=300.0) as response:
            assert response.status_code == 200, f'第 {index} 路问答返回 {response.status_code}'
            event = ''
            for line in response.iter_lines():
                if line.startswith('event:'):
                    event = line.split(':', 1)[1].strip()
                elif line.startswith('data:'):
                    frames.append((event, line.split(':', 1)[1].strip()))
        return frames

    results, wall = _run_burst(ask, range(BURST))
    broken = []
    for index, (frames, seconds) in enumerate(results):
        events = [event for event, _ in frames]
        body_ok = any(json.loads(payload or '{}').get('content')
                      for event, payload in frames if event == 'token')
        if not frames or 'done' not in events or not body_ok:
            broken.append((index, seconds, events[:8]))
    assert not broken, f'并发问答中有会话未正常收尾: {broken}'
    print(f'[perf-002] {BURST} 路并发问答，墙钟 {wall} s，各路耗时 {[s for _, s in results]}')


def test_five_parallel_retrievals(ks, sentinel_kb):
    """[FIT-knowledge-service-perf-003] Five simultaneous retrieval calls all return evidence."""
    base_id = f"doc_{sentinel_kb['kb']['id']}"

    def retrieve(index: int):
        return ks.retrieve('测试环境的归档周期是多久？', [base_id], retrieve_type=0, top_k=5)

    results, wall = _run_burst(retrieve, range(BURST))
    broken = [(index, str(body)[:160]) for index, (body, _) in enumerate(results)
              if not flatten_hits(body)]
    assert not broken, f'并发检索中有空结果: {broken}'
    hit_counts = [len(flatten_hits(body)) for body, _ in results]
    assert min(hit_counts) >= 1, f'并发检索命中数异常: {hit_counts}'
    print(f'[perf-003] {BURST} 次并发检索，墙钟 {wall} s，命中数 {hit_counts}')
