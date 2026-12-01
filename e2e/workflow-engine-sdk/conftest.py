"""workflow-engine-sdk e2e suite conftest.

Loads the e2e/.env.local contract (service URLs + tokens) without hardcoding
secrets, and exposes read-only fixtures shared by all four test modules.
"""

from __future__ import annotations

import pytest
from dotenv import load_dotenv

from _helpers import ENV_LOCAL_PATH, SEED_CARDS_PATH, load_seed_cards


def pytest_configure(config) -> None:
    load_dotenv(ENV_LOCAL_PATH, override=False)


@pytest.fixture(scope="session")
def seed_cards() -> list[dict]:
    """Read-only AgentCard set from mockagent registry_seed (OpenAN-Stub)."""
    return load_seed_cards()


@pytest.fixture(scope="session")
def seed_cards_path() -> str:
    return str(SEED_CARDS_PATH)


@pytest.fixture(scope="session")
def mockagent_gateway_url() -> str:
    import os

    return (os.environ.get("MOCKAGENT_GATEWAY_URL") or "http://127.0.0.1:9300").rstrip("/")
