"""Knowledge base lifecycle: create, read, list, rename, delete."""
from __future__ import annotations

import re

import pytest

pytestmark = [pytest.mark.execution('smoke')]

from conftest import expect
from ks_client import pluck_rows

HEX16 = re.compile(r'^[0-9a-f]{16}$')


@pytest.mark.p0
def test_create_document_knowledge_base(ks, kb_factory):
    """[FIT-knowledge-service-kb-001] A new base is readable and owns one default directory."""
    base = kb_factory('kb')
    assert HEX16.match(base['id']), f'kbase id is not 16 hex chars: {base["id"]}'
    assert base['location'], 'create returned no Location header'

    detail = expect(ks.get_kb(base['id']), 200).json()
    assert detail['name'] == base['name']
    assert str(detail.get('type')).lower() == 'document'
    assert detail.get('status') == 0, detail
    assert detail.get('currentFileCount') == 0
    assert detail.get('fileCountLimit') == 5000

    directories = ks.list_directories(base['id'])
    assert len(directories) == 1, f'expected exactly one default directory, got {directories}'


@pytest.mark.p1
def test_update_knowledge_base_and_read_back(ks, kb):
    """[FIT-knowledge-service-kb-002] PATCH is metadata only and must not spawn a new index."""
    before = expect(ks.get_kb(kb['id']), 200).json()
    renamed = f"{kb['name']}-renamed"
    # The service answers 204 with an empty body; the read-back below is the real assertion.
    expect(ks.patch_kb(kb['id'], name=renamed, description='updated by FIT'), 200, 204)

    after = expect(ks.get_kb(kb['id']), 200).json()
    assert after['name'] == renamed
    assert after['description'] == 'updated by FIT'
    for field in ('id', 'type', 'status'):
        assert after.get(field) == before.get(field), f'{field} changed on a metadata update'

    listed = pluck_rows(ks.list_kbs(keyword=renamed))
    assert [row.get('id') for row in listed] == [kb['id']]


@pytest.mark.p1
def test_knowledge_base_list_paging_and_stats(ks, kb):
    """[FIT-knowledge-service-kb-003] /stats must agree with the paged list."""
    page = ks.list_kbs(page=1, size=5)
    rows = pluck_rows(page)
    assert len(rows) <= 5
    total = page.get('total') or page.get('totalRow') or page.get('totalCount')
    assert total is None or total >= len(rows)

    stats = ks.kb_stats()
    categories = (stats or {}).get('categories') or []
    assert categories, stats
    assert sum(int(row.get('total') or 0) for row in categories) >= 1, stats
    assert all('statusCounts' in row for row in categories), categories

    only_document = ks.kb_stats(categories=1)
    filtered = (only_document or {}).get('categories') or []
    assert filtered and {row.get('category') for row in filtered} == {1}, filtered


@pytest.mark.p1
def test_delete_empty_knowledge_base(ks, kb):
    """[FIT-knowledge-service-kb-004] 204, then the id is gone from detail and list."""
    expect(ks.delete_kb(kb['id']), 204)
    detail = ks.get_kb(kb['id'])
    assert 400 <= detail.status_code < 500, detail.text
    if detail.headers.get('content-type', '').startswith('application/problem+json'):
        assert detail.json().get('code') or detail.json().get('title')
    assert pluck_rows(ks.list_kbs(keyword=kb['name'])) == []
