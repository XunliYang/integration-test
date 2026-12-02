"""Append-only JSON-lines evidence logs (agent.jsonl / client.jsonl)."""
from __future__ import annotations

import dataclasses
import json
import threading
import time
from pathlib import Path
from typing import Any


def plain(value: Any):
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return {field.name: plain(getattr(value, field.name)) for field in dataclasses.fields(value)}
    if isinstance(value, dict):
        return {str(key): plain(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [plain(item) for item in value]
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    if hasattr(value, "value"):
        return value.value
    return str(value)


def error_payload(error: BaseException) -> dict:
    payload = {"exception": type(error).__name__, "message": str(error)}
    for attribute in ("code_str", "code"):
        value = getattr(error, attribute, None)
        if value:
            payload["code"] = str(value)
            break
    for attribute in ("errors", "failed_parameters"):
        value = getattr(error, attribute, None)
        if value:
            payload[attribute] = plain(value)
    facts = getattr(error, "facts", None)
    if facts:
        payload["facts"] = plain(facts)
    return payload


class EvidenceLog:
    def __init__(self, path: Path, role: str):
        self.path = Path(path)
        self.role = role
        self._lock = threading.Lock()
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def reset(self) -> None:
        with self._lock:
            self.path.write_text("", encoding="utf-8")

    def record(self, method: str, *, template_uri: str | None = None, context: Any = None, success: bool = True,
              result: Any = None, error: BaseException | None = None, message_id: str | None = None, **extra) -> dict:
        entry = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime()) + "Z", "role": self.role, "method": method,
                 "template_uri": template_uri, "negotiation_context": plain(context) if context is not None else None,
                 "message_id": message_id, "success": success}
        if error is not None:
            entry["error"] = error_payload(error)
        elif result is not None:
            entry["result"] = plain(result)
        entry.update(plain(extra))
        with self._lock:
            with self.path.open("a", encoding="utf-8") as stream:
                stream.write(json.dumps(entry, ensure_ascii=False) + "\n")
        return entry

    def entries(self) -> list[dict]:
        if not self.path.is_file():
            return []
        return [json.loads(line) for line in self.path.read_text(encoding="utf-8").splitlines() if line.strip()]
