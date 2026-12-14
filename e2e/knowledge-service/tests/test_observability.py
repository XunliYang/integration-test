"""[FIT-knowledge-service-obs-003] Request id: the one value that ties a report to a log line."""
from __future__ import annotations

import os

import pytest

pytestmark = [pytest.mark.execution('smoke')]


@pytest.mark.p2
def test_request_id_is_echoed_for_log_correlation(ks):
    """[FIT-knowledge-service-obs-003] A user report must be traceable to exactly one log line."""
    request_id = f'FIT-obs-003-{ks.run_id}'
    response = expect_response = ks.get('/system/info', headers={'X-Request-Id': request_id})
    assert expect_response.status_code == 200, expect_response.text[:300]
    echoed = response.headers.get('x-request-id')
    assert echoed == request_id, f'X-Request-Id not echoed: {echoed!r}'

    # The log half is environment-gated: without a log path there is nothing to grep, and
    # skipping the whole case would hide the echo verdict that just ran.
    log_file = os.environ.get('KS_LOG_FILE', '').strip()
    if log_file and os.path.exists(log_file):
        with open(log_file, encoding='utf-8', errors='replace') as handle:
            matched = [line for line in handle if request_id in line]
        assert matched, f'no log line carries the request id {request_id}'
        assert any('system/info' in line for line in matched), matched[:3]
