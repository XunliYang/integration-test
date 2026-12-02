"""Readers over the evidence of a case (``events.jsonl``, ``agent.jsonl``, ``client.jsonl``) for the assertions.

Pure functions on plain dictionaries: importable on the test host, which has nothing beyond pytest.
"""
from __future__ import annotations

import re
import uuid
from typing import Any

from a2at.config import EXTENSION_URIS, NEGOTIATION_CONTEXT_KEY, TEMPLATE_URI_KEY

NEGOTIATION = EXTENSION_URIS["Negotiation-T"]
TASK = EXTENSION_URIS["Task-T"]
NOTIFICATION = EXTENSION_URIS["Notification-T"]
AUTHORIZATION = EXTENSION_URIS["Authorization-T"]
HEADING = re.compile(r"^## (.+)$", re.M)


def agent_events(events: list[dict]) -> list[dict]:
    """What the agent emitted (task, status, artifact and message events), without the requests of the client."""
    return [event for event in events if event.get("kind") != "request"]


def requests(events: list[dict]) -> list[dict]:
    """The messages the client sent, in order."""
    return [event for event in events if event.get("kind") == "request"]


def messages(events: list[dict]) -> list[dict]:
    return [event for event in events if event.get("kind") == "message"]


def artifacts(events: list[dict]) -> list[dict]:
    return [event for event in events if event.get("kind") == "artifact"]


def states(events: list[dict]) -> list[str]:
    """The task state sequence of the task and status events."""
    return [event["state"] for event in events if event.get("kind") in ("task", "status") and event.get("state")]


def sequence(events: list[dict]) -> list[str]:
    """One token per agent event: the kind, with the state for task and status events."""
    return [f"{event['kind']}:{event['state']}" if event.get("kind") in ("task", "status") and event.get("state") else event["kind"] for event in agent_events(events)]


def carries(event: dict, family: str) -> bool:
    return EXTENSION_URIS[family] in (event.get("metadata") or {})


def prompt_of(event: dict, family: str) -> str:
    return (event.get("metadata") or {}).get(EXTENSION_URIS[family], "")


def template_of(event: dict) -> str | None:
    return (event.get("metadata") or {}).get(TEMPLATE_URI_KEY)


def context_of(event: dict) -> dict:
    return (event.get("metadata") or {}).get(NEGOTIATION_CONTEXT_KEY) or {}


def proposals(events: list[dict]) -> list[dict]:
    """The propose messages of the conversation, in order."""
    return [event for event in events if event.get("kind") in ("message", "request") and carries(event, "Negotiation-T")
            and str(context_of(event).get("performative", "")).upper() == "PROPOSE"]


def is_uuid(value: Any) -> bool:
    try:
        return str(uuid.UUID(str(value))) == str(value)
    except (ValueError, AttributeError, TypeError):
        return False


def headings(prompt: str) -> list[str]:
    return HEADING.findall(prompt)


def methods(entries: list[dict]) -> list[str]:
    return [entry["method"] for entry in entries]


def records(entries: list[dict], method: str) -> list[dict]:
    return [entry for entry in entries if entry["method"] == method]


def data_of(entry: dict) -> dict:
    return (entry.get("result") or {}).get("data") or {}


def failed(entries: list[dict]) -> list[dict]:
    return [entry for entry in entries if not entry.get("success")]


def is_subsequence(actual: list, expected: list) -> bool:
    iterator = iter(actual)
    return all(any(item == candidate for candidate in iterator) for item in expected)
