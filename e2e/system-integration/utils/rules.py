from __future__ import annotations

import json
from pathlib import Path

from utils.mock_llm_client import MockLlmClient

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
RULE_FIXTURES = FIXTURES / "mock_rules"


def load_rules(fixture: str, *, retrieval: dict | None = None, generation: dict | None = None) -> dict:
    """Rule payload for ``PUT /_control/overrides`` from a fixture plus the case's tables."""
    with (RULE_FIXTURES / f"{fixture}.json").open(encoding="utf-8") as handle:
        payload = json.load(handle)
    return {
        "overrides": list(payload.get("overrides") or []),
        "retrieval": dict(retrieval or {}),
        "generation": dict(generation or {}),
    }


def rules(*, retrieval: dict | None = None, generation: dict | None = None, overrides: list | None = None) -> dict:
    return {"overrides": list(overrides or []), "retrieval": dict(retrieval or {}), "generation": dict(generation or {})}


def install(client: MockLlmClient, payload: dict) -> None:
    client.set_rules(payload)


__all__ = ["MockLlmClient", "load_rules", "rules", "install"]
