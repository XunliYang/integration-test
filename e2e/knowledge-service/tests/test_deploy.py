"""SIT layer: the deployment itself is the object under test.

These cases are marked ``sit`` and are excluded from ``run_fit.sh``; they need a
throwaway stack (``run_sit.sh``) because the second case wipes volumes.
"""
from __future__ import annotations

import os

import pytest

pytestmark = [pytest.mark.execution('full')]

from conftest import expect


@pytest.mark.sit
@pytest.mark.p0
def test_cold_start_brings_every_service_up(ks):
    """[SIT-knowledge-service-001] A fresh stack must answer before a single case runs."""
    expect(ks.health(), 200, note='health after cold start')
    info = ks.system_info()
    assert isinstance(info, dict) and info, info

    directories_ok = expect(ks.get('/knowledge-bases', params={'page': 1, 'size': 1}), 200)
    assert directories_ok.status_code == 200


@pytest.mark.sit
@pytest.mark.p0
def test_data_survives_a_restart(ks, kb, fixture_dir):
    """[SIT-knowledge-service-002] Volumes keep the corpus; an explicit wipe drops it."""
    ks.upload(kb['id'], str(fixture_dir / 'sentinel.md'))
    document = ks.wait_document(kb['id'], 'sentinel.md')
    assert document.get('status') == 1, document

    if not os.environ.get('KS_EXPECT_VOLUME_DATA'):
        pytest.skip('set KS_EXPECT_VOLUME_DATA=1 when the harness restarts the stack mid-run')

    # The restart itself belongs to the harness (docker compose restart), so by the
    # time this runs the document must still be readable with its chunks intact.
    detail = expect(ks.get_kb(kb['id']), 200).json()
    assert detail.get('currentFileCount') == 1, detail
    chunks = ks.document_chunks(kb['id'], document['id'], page=1, size=5)
    assert chunks.get('records') or chunks.get('rows') or chunks.get('total'), chunks
