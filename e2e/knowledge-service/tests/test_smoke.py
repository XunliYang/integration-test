"""[FIT-knowledge-service-sys-001] The system surface: health is a session-fixture gate,
option lists and size limits are asserted here.
"""
from __future__ import annotations

import pytest

pytestmark = [pytest.mark.execution('smoke')]

from conftest import expect
from ks_client import first_model_name, pluck_rows

@pytest.mark.p0
def test_system_option_lists_are_populated(ks):
    """[FIT-knowledge-service-sys-001] Every option list the console renders comes from here."""
    info = ks.system_info()
    assert {'deployedBy', 'ais'} <= set(info), info

    llm = pluck_rows(ks.models_of('llm'))
    assert llm, 'no LLM model is registered, chat cannot work'
    assert first_model_name(llm), llm[0]

    embedding = pluck_rows(ks.models_of('embedding'))
    assert embedding, 'no Embedding model is registered, ingestion cannot work'

    rerank = ks.models_of('rerank')
    assert isinstance(rerank, (list, dict)), rerank

    limits = ks.file_size_limits(category=1)
    assert isinstance(limits, dict) and limits, limits
    assert any(isinstance(value, (int, float, str)) for value in limits.values()), limits
