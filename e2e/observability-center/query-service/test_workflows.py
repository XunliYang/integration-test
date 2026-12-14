# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Huawei Technologies Co., Ltd. All Rights Reserved.
"""FIT-observability-center-query-service-002/007/008: list workflows, 404, 400."""
import pytest


@pytest.mark.feature("observability-center")
@pytest.mark.environment("online")
@pytest.mark.components("observability-center")
@pytest.mark.priority("P0")
@pytest.mark.execution("smoke")
@pytest.mark.case_id("FIT-observability-center-query-service-002")
@pytest.mark.milestone("26-winter")
def test_list_workflows_returns_items(client):
    """FIT-observability-center-query-service-002: list workflows returns items"""
    resp = client.post("/api/v1/observability/workflows", json={"limit": 20})
    assert resp.status_code == 200
    data = resp.json()
    assert "items" in data, f"response missing 'items': {data}"
    assert isinstance(data["items"], list)
    if data["items"]:
        item = data["items"][0]
        assert "runId" in item, f"item missing 'runId': {item}"
        assert "status" in item, f"item missing 'status': {item}"


@pytest.mark.feature("observability-center")
@pytest.mark.environment("online")
@pytest.mark.components("observability-center")
@pytest.mark.priority("P2")
@pytest.mark.execution("smoke")
@pytest.mark.case_id("FIT-observability-center-query-service-007")
@pytest.mark.milestone("26-winter")
def test_get_nonexistent_workflow_returns_404(client):
    """FIT-observability-center-query-service-007: 404 for nonexistent runId"""
    resp = client.get("/api/v1/observability/workflows/nonexistent-runId-99999")
    assert resp.status_code == 404


@pytest.mark.feature("observability-center")
@pytest.mark.environment("online")
@pytest.mark.components("observability-center")
@pytest.mark.priority("P2")
@pytest.mark.execution("smoke")
@pytest.mark.case_id("FIT-observability-center-query-service-008")
@pytest.mark.milestone("26-winter")
def test_list_workflows_invalid_query_returns_400(client):
    """FIT-observability-center-query-service-008: 400 for invalid query parameters"""
    resp = client.post("/api/v1/observability/workflows", json={"limit": -1})
    assert resp.status_code == 400
