"""The retrieval contract external callers depend on."""
from __future__ import annotations

import pytest

pytestmark = [pytest.mark.execution('full')]

from ks_client import chunk_text, flatten_hits, pluck_rows

SENTINEL = '测试环境的归档周期为 30 天'
QUESTION = '测试环境的归档周期是多久？'


def _base(kbase_id: str) -> str:
    return f'doc_{kbase_id}'


def _chunk_id(chunk: dict) -> str:
    for key in ('id', 'chunkId', 'chunk_id'):
        if chunk.get(key):
            return str(chunk[key])
    return ''


def _text(chunk: dict) -> str:
    return chunk_text(chunk)


@pytest.mark.p0
def test_retrieve_with_vector_and_keyword(ks, sentinel_kb):
    """[FIT-knowledge-service-retrieval-001] Both modes hit the same sentinel evidence."""
    base_id = _base(sentinel_kb['kb']['id'])
    vector = ks.retrieve(QUESTION, [base_id], retrieve_type=0, top_k=8)
    hits = flatten_hits(vector)
    assert hits, f'vector retrieval returned no hits: {vector}'
    assert any(SENTINEL in _text(hit) for hit in hits), [_text(hit)[:60] for hit in hits]

    keyword = flatten_hits(ks.retrieve(QUESTION, [base_id], retrieve_type=1, top_k=8))
    assert keyword, 'keyword retrieval returned no hits'
    assert any(SENTINEL in _text(hit) for hit in keyword), [_text(hit)[:60] for hit in keyword]


@pytest.mark.p1
def test_vector_and_keyword_share_one_schema(ks, sentinel_kb):
    """[FIT-knowledge-service-retrieval-002] Callers switch type at runtime, so the shape must match."""
    base_id = _base(sentinel_kb['kb']['id'])
    vector = flatten_hits(ks.retrieve(QUESTION, [base_id], retrieve_type=0, top_k=5))
    keyword = flatten_hits(ks.retrieve(QUESTION, [base_id], retrieve_type=1, top_k=5))
    assert vector and keyword
    shared = {'chunkId', 'content', 'score'}
    assert shared <= set(vector[0]) and shared <= set(keyword[0]), (sorted(vector[0]), sorted(keyword[0]))

    limited = flatten_hits(ks.retrieve(QUESTION, [base_id], retrieve_type=0, top_k=3))
    assert len(limited) <= 3


@pytest.mark.p1
def test_top_k_bound_and_base_filter(ks, kb_factory, fixture_dir):
    """[FIT-knowledge-service-retrieval-003] top_k caps the answer; baseList restricts the source."""
    first = kb_factory('retrieval')
    second = kb_factory('retrieval')
    for base in (first, second):
        ks.upload(base['id'], str(fixture_dir / 'sentinel.md'))
        document = ks.wait_document(base['id'], 'sentinel.md')
        assert document.get('status') == 1, document

    only_first = flatten_hits(ks.retrieve(QUESTION, [_base(first['id'])], top_k=3))
    assert len(only_first) <= 3
    assert {hit.get('baseName') for hit in only_first} == {f"doc_{first['id']}"}, only_first

    both = flatten_hits(ks.retrieve(QUESTION, [_base(first['id']), _base(second['id'])], top_k=80))
    assert len(both) <= 80
    assert {_chunk_id(hit) for hit in both}, 'no chunk ids in the combined search'

    lower_bound = flatten_hits(ks.retrieve(QUESTION, [_base(first['id'])], top_k=5, priority=0))
    assert len(lower_bound) <= 5
    assert set(lower_bound[0]) == set(only_first[0])
