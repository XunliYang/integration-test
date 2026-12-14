# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Huawei Technologies Co., Ltd. All Rights Reserved.
"""Shared fixtures for observability-center query-service integration tests.

Provides an httpx AsyncClient that connects to the running query-service
at OBS_QUERY_SERVICE_URL. All tests are skipped when the service is not
available.
"""
import os
import asyncio
import httpx
import pytest

BASE_URL = os.getenv("OBS_QUERY_SERVICE_URL", "").rstrip("/")


def _service_available() -> bool:
    if not BASE_URL:
        return False
    try:
        r = httpx.get(f"{BASE_URL}/healthz", timeout=5)
        return r.status_code == 200
    except Exception:
        return False


pytestmark = pytest.mark.skipif(
    not _service_available(),
    reason="OBS_QUERY_SERVICE_URL not set or service unreachable",
)


@pytest.fixture
def base_url():
    return BASE_URL


@pytest.fixture
def client():
    with httpx.Client(base_url=BASE_URL, timeout=30) as c:
        yield c


@pytest.fixture(scope="session")
def known_run_id(client=None) -> str:
    """Discover a real runId from the list endpoint for detail/trace/log/metric tests."""
    if not BASE_URL:
        pytest.skip("OBS_QUERY_SERVICE_URL not set")
    with httpx.Client(base_url=BASE_URL, timeout=30) as c:
        resp = c.post("/api/v1/observability/workflows", json={"limit": 1})
        assert resp.status_code == 200
        data = resp.json()
        items = data.get("items", [])
        if not items:
            pytest.skip("no workflows ingested — need at least one workflow to run detail tests")
        return items[0]["runId"]
