# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Huawei Technologies Co., Ltd. All Rights Reserved.
"""FIT-observability-center-query-service-003..006: workflow detail, trace, logs, metrics."""
import pytest


@pytest.mark.feature("observability-center")
@pytest.mark.environment("online")
@pytest.mark.components("observability-center")
@pytest.mark.priority("P1")
@pytest.mark.execution("full")
@pytest.mark.case_id("FIT-observability-center-query-service-003")
@pytest.mark.milestone("26-winter")
def test_get_workflow_detail(client, known_run_id):
    """FIT-observability-center-query-service-003: get workflow detail by runId"""
    resp = client.get(f"/api/v1/observability/workflows/{known_run_id}")
    assert resp.status_code == 200
    data = resp.json()
    assert "traceId" in data or "runId" in data, f"response missing traceId/runId: {data}"
    assert "spanCount" in data or "psop" in data, f"response missing spanCount/psop: {data}"


@pytest.mark.feature("observability-center")
@pytest.mark.environment("online")
@pytest.mark.components("observability-center")
@pytest.mark.priority("P1")
@pytest.mark.execution("full")
@pytest.mark.case_id("FIT-observability-center-query-service-004")
@pytest.mark.milestone("26-winter")
def test_get_trace_returns_otlp_spans(client, known_run_id):
    """FIT-observability-center-query-service-004: get trace returns OTLP spans"""
    resp = client.post(
        f"/api/v1/observability/workflows/{known_run_id}/trace",
        json={"includeAttributes": True, "includeEvents": True, "includeLinks": True},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert "resourceSpans" in data, f"response missing 'resourceSpans': {data}"
    assert isinstance(data["resourceSpans"], list)
    assert len(data["resourceSpans"]) > 0, "resourceSpans should be non-empty"


@pytest.mark.feature("observability-center")
@pytest.mark.environment("online")
@pytest.mark.components("observability-center")
@pytest.mark.priority("P1")
@pytest.mark.execution("full")
@pytest.mark.case_id("FIT-observability-center-query-service-005")
@pytest.mark.milestone("26-winter")
def test_get_logs_returns_items(client, known_run_id):
    """FIT-observability-center-query-service-005: get logs returns log items"""
    resp = client.post(
        f"/api/v1/observability/workflows/{known_run_id}/logs",
        json={"limit": 100},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert "items" in data, f"response missing 'items': {data}"
    assert isinstance(data["items"], list)


@pytest.mark.feature("observability-center")
@pytest.mark.environment("online")
@pytest.mark.components("observability-center")
@pytest.mark.priority("P1")
@pytest.mark.execution("full")
@pytest.mark.case_id("FIT-observability-center-query-service-006")
@pytest.mark.milestone("26-winter")
def test_get_metrics_returns_signals(client, known_run_id):
    """FIT-observability-center-query-service-006: get metrics returns signals"""
    resp = client.post(
        f"/api/v1/observability/workflows/{known_run_id}/metrics",
        json={"windowMin": 5, "step": "15s"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert "signals" in data or "sourceStatus" in data, f"response missing signals/sourceStatus: {data}"
