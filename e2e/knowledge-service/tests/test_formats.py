"""Format matrix and the operator catalogue: the two remaining document-path FIT cases."""
from __future__ import annotations

import pytest

pytestmark = [pytest.mark.execution('full')]

from conftest import expect
from ks_client import chunk_text, pluck_rows

# One fixture per advertised text format. ``sentinel.md`` and ``report.docx`` already
# have dedicated cases (doc-001, doc-002), so the matrix starts from the remaining six.
REMAINING_FORMATS = ['plain.txt', 'page.html', 'table.csv',
                     'table.xlsx', 'slides.pptx', 'manual.pdf']

# The extension list the split-operator catalogue has to answer for.
ADVERTISED_EXTENSIONS = ['md', 'docx', 'txt', 'html', 'csv', 'xlsx', 'pptx', 'pdf']


@pytest.mark.p1
def test_ingest_the_remaining_formats(ks, kb_factory, fixture_dir):
    """[FIT-knowledge-service-doc-003] Every advertised text format reaches ``status=1``."""
    base = kb_factory('formats')

    for name in REMAINING_FORMATS:
        ks.upload(base['id'], str(fixture_dir / name))
        document = ks.wait_document(base['id'], name)
        assert document.get('status') == 1, f'{name}: {document}'
        assert int(document.get('chunkCount') or 0) > 0, f'{name}: {document}'

        chunks = pluck_rows(ks.document_chunks(base['id'], document['id'], page=1, size=5))
        assert chunks, f'{name}: ingested but no chunks are readable'
        assert any(chunk_text(chunk).strip() for chunk in chunks), \
            f'{name}: chunks carry no text'

        content = expect(ks.document_content(base['id'], document['id']), 200)
        assert content.content, f'{name}: downloaded content is empty'

        found = ks.find_document(base['id'], name)
        assert found, f'{name}: not visible in the document listing'


@pytest.mark.p1
def test_operator_catalogue_and_template(ks):
    """[FIT-knowledge-service-ops-001] The catalogue answers for every advertised format."""
    advertised = []
    for suffix in ADVERTISED_EXTENSIONS:
        operators = ks.support_operators(suffix)
        assert operators, f'no split operator is registered for .{suffix}'
        for operator in operators:
            assert operator.get('name') or operator.get('nameEn'), operator
            assert operator.get('module') == 'text_split', operator
        advertised.append(suffix)

    assert len(advertised) == len(ADVERTISED_EXTENSIONS)

    # The catalogue is only usable if a blank package can be obtained from it.
    # `/operators/template` requires the operator type, so read the type list first.
    types = expect(ks.get('/operators/types'), 200).json()
    type_keys = [t.get('key') or t.get('value') or t.get('type') for t in types]
    type_keys = [key for key in type_keys if key]
    assert 'text_split' in type_keys, type_keys
    template = expect(ks.get('/operators/template', params={'type': 'text_split'}), 200)
    assert template.content, 'the operator template is empty'
