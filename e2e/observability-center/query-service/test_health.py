# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Huawei Technologies Co., Ltd. All Rights Reserved.
"""FIT-observability-center-query-service-001: healthz endpoint."""
import pytest


@pytest.mark.feature("observability-center")
@pytest.mark.environment("online")
@pytest.mark.components("observability-center")
@pytest.mark.priority("P0")
@pytest.mark.execution("smoke")
@pytest.mark.case_id("FIT-observability-center-query-service-001")
@pytest.mark.milestone("26-winter")
def test_healthz_returns_ready_status(client):
    """FIT-observability-center-query-service-001: healthz returns ready status"""
    resp = client.get("/healthz")
    assert resp.status_code == 200
    data = resp.json()
    assert "status" in data, f"response missing 'status' field: {data}"
    sources = data.get("sources", {})
    assert "trace" in sources, f"sources missing 'trace': {sources}"
    assert "metric" in sources, f"sources missing 'metric': {sources}"
    assert "log" in sources, f"sources missing 'log': {sources}"
