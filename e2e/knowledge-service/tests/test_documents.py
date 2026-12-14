"""Ingestion: upload, parse, slice, download and keyword search over chunks."""
from __future__ import annotations

import hashlib

import pytest

pytestmark = [pytest.mark.execution('full')]

from conftest import expect
from ks_client import chunk_text, pluck_rows

SENTINEL = '测试环境的归档周期为 30 天'


def _chunk_id(chunk: dict) -> str:
    for key in ('id', 'chunkId', 'chunk_id'):
        if chunk.get(key):
            return str(chunk[key])
    return ''


@pytest.mark.p0
def test_ingest_markdown_end_to_end(ks, sentinel_kb):
    """[FIT-knowledge-service-doc-001] One unit over the whole Markdown path."""
    base, document = sentinel_kb['kb'], sentinel_kb['document']
    assert document.get('status') == 1, document
    assert int(document.get('failReason') or 0) or not document.get('failReason')
    assert int(document.get('chunkCount') or 0) > 0, document

    chunks = pluck_rows(ks.document_chunks(base['id'], document['id'], page=1, size=10))
    assert chunks, 'no chunks returned for an ingested document'
    assert any(SENTINEL in chunk_text(chunk) for chunk in chunks), \
        f'the sentinel sentence is not in any chunk: {[chunk_text(c)[:60] for c in chunks]}'

    response = expect(ks.document_content(base['id'], document['id']), 200)
    # The service streams octet-stream with an explicit Content-Length; it sets no
    # Content-Disposition, so that header is not part of the contract.
    assert response.headers.get('content-type', '').startswith('application/octet-stream')
    assert int(response.headers.get('content-length') or -1) == len(response.content)
    assert hashlib.sha256(response.content).hexdigest() == \
        hashlib.sha256(sentinel_kb['fixture'].read_bytes()).hexdigest()


@pytest.mark.p0
def test_ingest_docx_with_merged_cells(ks, kb_factory, fixture_dir):
    """[FIT-knowledge-service-doc-002] A merged-cell table must not lose its text."""
    base = kb_factory('doc')
    ks.upload(base['id'], str(fixture_dir / 'report.docx'))
    document = ks.wait_document(base['id'], 'report.docx')
    assert document.get('status') == 1, document

    chunks = pluck_rows(ks.document_chunks(base['id'], document['id'], page=1, size=50))
    joined = '\n'.join(chunk_text(chunk) for chunk in chunks)
    assert '热数据' in joined and '冷数据' in joined, joined[:500]
    assert SENTINEL in joined


@pytest.mark.p1
def test_chunk_pagination_of_one_document(ks, sentinel_kb):
    """[FIT-knowledge-service-doc-004] Two windows must not overlap; order=asc must be honoured."""
    base, document = sentinel_kb['kb'], sentinel_kb['document']
    first = pluck_rows(ks.document_chunks(base['id'], document['id'], page=1, size=5))
    second = pluck_rows(ks.document_chunks(base['id'], document['id'], page=2, size=5))
    first_ids = {_chunk_id(chunk) for chunk in first}
    second_ids = {_chunk_id(chunk) for chunk in second}
    assert first_ids, 'page 1 is empty'
    assert not (first_ids & second_ids), 'page 2 repeats chunks from page 1'

    ascending = pluck_rows(ks.document_chunks(base['id'], document['id'], page=1, size=1000,
                                              order='asc'))
    ids = [_chunk_id(chunk) for chunk in ascending if _chunk_id(chunk)]
    assert ids == sorted(ids), 'order=asc did not return ascending chunk ids'


@pytest.mark.p1
def test_keyword_search_over_chunks(ks, sentinel_kb):
    """[FIT-knowledge-service-doc-005] Keyword hits must be a subset of the unfiltered listing."""
    base = sentinel_kb['kb']
    matched = pluck_rows(ks.kbase_chunks(base['id'], keyword='归档', page=1, size=20))
    assert matched, 'keyword search over chunks returned nothing'
    assert all('归档' in chunk_text(chunk) for chunk in matched), \
        [chunk_text(chunk)[:60] for chunk in matched]

    unfiltered = {_chunk_id(chunk) for chunk in pluck_rows(ks.kbase_chunks(base['id'], page=1, size=20))}
    assert {_chunk_id(chunk) for chunk in matched} <= unfiltered
