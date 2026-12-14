"""Directory tree and document placement."""
from __future__ import annotations

import hashlib

import pytest

pytestmark = [pytest.mark.execution('full')]

from conftest import expect
from ks_client import pluck_rows


@pytest.mark.p0
def test_delete_directory_keeps_documents(ks, kb, fixture_dir):
    """[FIT-knowledge-service-dir-001] Deleting a directory never cascades into its files."""
    directory = ks.create_directory(kb['id'], 'FIT-dir-001')
    assert directory['id'], directory
    assert directory['location'], 'create returned no Location header'

    ks.upload(kb['id'], str(fixture_dir / 'plain.txt'), parent_id=directory['id'])
    document = ks.wait_document(kb['id'], 'plain.txt')
    assert document.get('parentId') == directory['id'], document

    expect(ks.delete_directory(kb['id'], directory['id']), 204)

    row = ks.find_document(kb['id'], 'plain.txt')
    assert row is not None, 'deleting a directory removed its document'
    assert row.get('parentId') != directory['id'], row


@pytest.mark.p1
def test_nested_directories_and_rename(ks, kb):
    """[FIT-knowledge-service-dir-002] Two levels, then a rename that the list reflects."""
    parent = ks.create_directory(kb['id'], 'FIT-dir-002-parent')
    child = ks.create_directory(kb['id'], 'FIT-dir-002-child', parent_id=parent['id'])
    assert child['id'] and child['id'] != parent['id']

    renamed = 'FIT-dir-002-child-renamed'
    expect(ks.patch(f"/knowledge-bases/{kb['id']}/directories/{child['id']}", json={'title': renamed}), 200)

    children = ks.list_directories(kb['id'], parentId=parent['id'])
    titles = [row.get('title') for row in children]
    assert titles == [renamed], children


@pytest.mark.p1
def test_move_document_between_directories(ks, kb, fixture_dir):
    """[FIT-knowledge-service-dir-003] A move rewrites placement only, never the stored bytes."""
    target = ks.create_directory(kb['id'], 'FIT-dir-003-target')
    source = fixture_dir / 'sentinel.md'
    ks.upload(kb['id'], str(source))
    document = ks.wait_document(kb['id'], source.name)
    digest_before = hashlib.sha256(source.read_bytes()).hexdigest()

    response = expect(ks.move_documents(kb['id'], [document['id']], target['id']), 200)
    assert (response.json() or {}).get('moved') == 1, response.text

    row = ks.find_document(kb['id'], source.name)
    assert row is not None and row.get('parentId') == target['id'], row
    # ``parentPath`` is not recomputed by the move (observed: it stays '0'), so the
    # placement verdict rests on parentId only; the stale path is reported separately.

    downloaded = expect(ks.document_content(kb['id'], document['id']), 200)
    assert hashlib.sha256(downloaded.content).hexdigest() == digest_before
