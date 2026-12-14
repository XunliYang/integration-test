from __future__ import annotations

import json

from utils.http import HttpError, HttpResult, request


class MockLlmError(RuntimeError):
    """The Mock LLM control API call could not be completed."""


class MockLlmClient:
    """Control-API client of the test-owned Mock LLM (``e2e/system-integration/utils/mock_llm``)."""

    def __init__(self, base_url: str):
        self.base_url = base_url.rstrip("/")

    def _call(self, method: str, path: str, *, json_body=None) -> HttpResult:
        try:
            return request(method, self.base_url + path, json_body=json_body, timeout=30.0)
        except HttpError as exc:
            raise MockLlmError(str(exc)) from exc

    def health(self) -> dict:
        res = self._call("GET", "/_control/health")
        if res.status != 200 or not (res.json or {}).get("ok"):
            raise MockLlmError(f"Mock LLM not healthy: HTTP {res.status} {res.body[:200]}")
        return res.json

    def rules(self) -> dict:
        res = self._call("GET", "/_control/overrides")
        if res.status != 200:
            raise MockLlmError(f"GET /_control/overrides: HTTP {res.status}")
        return res.json or {}

    def set_rules(self, rules: dict) -> None:
        """Replace every rule (overrides, retrieval table, generation table)."""
        res = self._call("PUT", "/_control/overrides", json_body=rules)
        if res.status != 200:
            raise MockLlmError(f"PUT /_control/overrides: HTTP {res.status} {res.body[:200]}")

    def clear_rules(self) -> None:
        res = self._call("DELETE", "/_control/overrides")
        if res.status not in (200, 204):
            raise MockLlmError(f"DELETE /_control/overrides: HTTP {res.status}")

    def assert_rules_empty(self) -> None:
        rules = self.rules()
        assert not rules.get("overrides"), f"Mock LLM overrides leaked: {rules.get('overrides')!r:.300}"
        assert not rules.get("retrieval"), f"Mock LLM retrieval rules leaked: {rules.get('retrieval')!r:.300}"
        assert not rules.get("generation"), f"Mock LLM generation rules leaked: {rules.get('generation')!r:.300}"

    def requests(self, limit: int = 200) -> list[dict]:
        res = self._call("GET", f"/_control/requests?limit={int(limit)}")
        if res.status != 200:
            raise MockLlmError(f"GET /_control/requests: HTTP {res.status}")
        payload = res.json or {}
        return payload.get("requests") or []

    def clear_requests(self) -> None:
        res = self._call("DELETE", "/_control/requests")
        if res.status not in (200, 204):
            raise MockLlmError(f"DELETE /_control/requests: HTTP {res.status}")

    def assert_requests_empty(self) -> None:
        assert self.requests() == [], "Mock LLM request capture leaked"

    # ---- helpers over the capture ---------------------------------------

    def bodies_containing(self, *substrings: str, path_suffix: str | None = None) -> list[dict]:
        """Captured requests whose path ends with ``path_suffix`` and whose body holds every substring."""
        found = []
        for entry in self.requests():
            if path_suffix and not str(entry.get("path", "")).endswith(path_suffix):
                continue
            body = entry.get("body")
            text = body if isinstance(body, str) else json.dumps(body, ensure_ascii=False)
            if all(s in text for s in substrings):
                found.append(entry)
        return found

    def chat_requests(self, *substrings: str) -> list[dict]:
        return self.bodies_containing(*substrings, path_suffix="/chat/completions")
