from __future__ import annotations

import time

import httpx

from utils.http import HttpError, HttpResult, request, stream
from utils.sse import read_stream

INTERNAL = "/rest/v1/orchestrate"
EXTERNAL = "/api/v1/orchestrate"
# Poll budget for the execution record: the center persists it in its `finally`
# after the SSE stream ends, so the first poll usually succeeds.
POLL_INTERVAL_SECONDS = 1.0
POLL_TIMEOUT_SECONDS = 60.0


class CenterError(RuntimeError):
    """The Orchestration Center call could not be completed."""


class CenterLoginError(RuntimeError):
    """The Orchestration Center login could not produce a usable token."""


class CenterClient:
    """Client for the Orchestration Center internal (``/rest/v1``) and external (``/api/v1``) APIs.

    Internal routes accept the session issued by ``POST /rest/v1/orchestrate/auth/login``
    (cookie ``session_token``, also valid as a Bearer header); external routes accept only
    the Bearer token of ``POST /api/v1/auth/token``.
    """

    def __init__(self, base_url: str, *, verify_tls: bool = False):
        self.base_url = base_url.rstrip("/")
        self.verify_tls = verify_tls
        self.session_token: str | None = None
        self.api_token: str | None = None

    # ---- transport -------------------------------------------------------

    def request(self, method: str, path: str, *, api: str = "internal", json_body=None,
                params: dict | None = None, timeout: float = 60.0) -> HttpResult:
        headers = {}
        token = self.session_token if api == "internal" else self.api_token
        if token:
            headers["Authorization"] = f"Bearer {token}"
        try:
            return request(method, self.base_url + path, json_body=json_body, headers=headers,
                           params=params, timeout=timeout, verify_tls=self.verify_tls)
        except HttpError as exc:
            raise CenterError(str(exc)) from exc

    def must(self, method: str, path: str, *, expect: int | tuple[int, ...] = 200, **kwargs) -> HttpResult:
        """Request and assert the HTTP status (the envelope is asserted by the case)."""
        res = self.request(method, path, **kwargs)
        expected = expect if isinstance(expect, tuple) else (expect,)
        if res.status not in expected:
            raise AssertionError(f"{method} {path}: expected HTTP {expected}, got {res.status} {res.body[:300]}")
        return res

    # ---- auth ------------------------------------------------------------

    def login(self, username: str, password: str) -> dict:
        token, res = self._login_call(username, password)
        if res.status_code != 200:
            raise CenterLoginError(f"login failed: HTTP {res.status_code} {res.text[:200]}")
        data = (res.json() or {}).get("data") or {}
        if not data.get("auth_required"):
            self.session_token = None
            self.api_token = None
            return {"auth_required": False}
        if not token:
            raise CenterLoginError("login returned auth_required=true without a session_token cookie")
        self.session_token = token
        api_token = self.request("POST", "/api/v1/auth/token", api="external",
                                 json_body={"username": username, "password": password})
        if api_token.status != 200:
            raise CenterLoginError(f"POST /api/v1/auth/token failed: HTTP {api_token.status} {api_token.body[:200]}")
        self.api_token = (api_token.json or {}).get("access_token")
        if not self.api_token:
            raise CenterLoginError("POST /api/v1/auth/token returned no access_token")
        return {"auth_required": True}

    def _login_call(self, username: str, password: str):
        """One login on a private client so the session cookie can be read back."""
        with httpx.Client(verify=self.verify_tls, timeout=60.0) as client:
            response = client.post(self.base_url + f"{INTERNAL}/auth/login",
                                   json={"username": username, "password": password})
        return response.cookies.get("session_token"), response

    # ---- workflows -------------------------------------------------------

    def create_workflow(self, psop: dict) -> str:
        res = self.must("POST", f"{INTERNAL}/workflows", json_body={"psop": psop}, expect=201)
        workflow_id = (res.json or {}).get("data", {}).get("workflow_id")
        if not workflow_id:
            raise AssertionError(f"create returned no workflow_id: {res.body[:300]}")
        return workflow_id

    def get_workflow(self, workflow_id: str) -> HttpResult:
        return self.request("GET", f"{INTERNAL}/workflows/{workflow_id}")

    def delete_workflow(self, workflow_id: str) -> HttpResult:
        return self.request("DELETE", f"{INTERNAL}/workflows/{workflow_id}")

    def list_workflows(self, *, limit: int = 100, offset: int = 0) -> list[dict]:
        res = self.must("GET", f"{INTERNAL}/workflows", params={"limit": limit, "offset": offset})
        data = res.json.get("data") if isinstance(res.json, dict) else None
        if not isinstance(data, list):
            raise AssertionError(f"workflow listing returned no list: {res.body[:300]}")
        return data

    def workflow_ids(self) -> set[str]:
        return {w.get("workflow_id") or w.get("id") for w in self.list_workflows()}

    # ---- templates -------------------------------------------------------

    def templates(self) -> list[dict]:
        res = self.must("GET", f"{INTERNAL}/templates")
        return res.data()

    def import_template(self, template_id: str) -> HttpResult:
        return self.must("POST", f"{INTERNAL}/templates/{template_id}/import", expect=201)

    # ---- execution (SSE) ---------------------------------------------------

    def _stream(self, path: str, params: dict) -> tuple[int, list[dict]]:
        headers = {}
        if self.session_token:
            headers["Authorization"] = f"Bearer {self.session_token}"
        try:
            with stream("GET", self.base_url + path, headers=headers, params=params,
                        verify_tls=self.verify_tls) as response:
                if response.status_code != 200:
                    body = response.read().decode("utf-8", errors="replace")
                    raise AssertionError(f"GET {path}: expected HTTP 200, got {response.status_code} {body[:300]}")
                return response.status_code, read_stream(response)
        except HttpError as exc:
            raise CenterError(str(exc)) from exc

    def execute_psop(self, psop_id: str, **params) -> list[dict]:
        """``GET /rest/v1/orchestrate/execute?psop_id=`` consumed to its end."""
        query = {"psop_id": psop_id, **{k: v for k, v in params.items() if v is not None}}
        _, frames = self._stream(f"{INTERNAL}/execute", query)
        return frames

    def execute_psop_external(self, psop_id: str, **params) -> list[dict]:
        query = {"psop_id": psop_id, **{k: v for k, v in params.items() if v is not None}}
        _, frames = self._stream(f"{EXTERNAL}/execute/{psop_id}", query)
        return frames

    def dispatch(self, intent: str, agent_name: str) -> list[dict]:
        """``GET /rest/v1/orchestrate/dispatch``: raw intent forwarded to one Host Agent."""
        _, frames = self._stream(f"{INTERNAL}/dispatch", {"intent": intent, "agent_name": agent_name})
        return frames

    def execute_by_task(self, task: str, **params) -> list[dict]:
        """``POST /api/v1/orchestrate/execute``: the center searches by ``task`` then dispatches.

        Pre-stream rejections (registry empty, busy) arrive as a JSON envelope and are
        asserted here; protocol-level outcomes (no match) arrive as SSE ``error`` frames.
        """
        body = {"task": task, **params}
        headers = {}
        if self.api_token:
            headers["Authorization"] = f"Bearer {self.api_token}"
        try:
            with stream("POST", self.base_url + f"{EXTERNAL}/execute", headers=headers, json_body=body,
                        verify_tls=self.verify_tls) as response:
                if response.status_code != 200:
                    detail = response.read().decode("utf-8", errors="replace")
                    raise AssertionError(
                        f"POST /api/v1/orchestrate/execute: expected HTTP 200, got {response.status_code} {detail[:300]}")
                return read_stream(response)
        except HttpError as exc:
            raise CenterError(str(exc)) from exc

    # ---- execution records ------------------------------------------------

    def execution_records(self) -> list[dict]:
        res = self.must("GET", f"{INTERNAL}/execution-records")
        data = res.json.get("data") if isinstance(res.json, dict) else None
        if not isinstance(data, list):
            raise AssertionError(f"execution-records returned no list: {res.body[:300]}")
        return data

    def execution_record(self, execution_id: str) -> HttpResult:
        return self.request("GET", f"{INTERNAL}/execution-records/{execution_id}")

    def records_for_psop(self, psop_id: str) -> list[dict]:
        return [r for r in self.execution_records() if r.get("psop_id") == psop_id]

    def wait_record_for_psop(self, psop_id: str, *, timeout: float = POLL_TIMEOUT_SECONDS) -> dict:
        """Bounded poll until exactly one record exists for the test-owned PSOP."""
        deadline = time.monotonic() + timeout
        last: list[dict] = []
        while True:
            last = self.records_for_psop(psop_id)
            if last:
                break
            if time.monotonic() >= deadline:
                raise TimeoutError(f"no execution record for psop {psop_id} within {timeout:g}s")
            time.sleep(POLL_INTERVAL_SECONDS)
        if len(last) != 1:
            raise AssertionError(f"expected exactly one execution record for {psop_id}, got {len(last)}")
        return last[0]

    def wait_record_named(self, psop_name: str, *, timeout: float = POLL_TIMEOUT_SECONDS) -> dict:
        """Bounded poll until exactly one record carries ``psop_name``.

        A raw-intent dispatch (no PSOP id) is recorded under ``dispatch-<epoch>`` with the Intent as
        its name (orchestrate/server/sse_executor.py), so the recalled PSOP's id does not find it.
        """
        deadline = time.monotonic() + timeout
        last: list[dict] = []
        while True:
            last = [r for r in self.execution_records() if r.get("psop_name") == psop_name]
            if last:
                break
            if time.monotonic() >= deadline:
                raise TimeoutError(f"no execution record named {psop_name} within {timeout:g}s")
            time.sleep(POLL_INTERVAL_SECONDS)
        if len(last) != 1:
            raise AssertionError(f"expected exactly one execution record named {psop_name}, got {len(last)}")
        return last[0]

    def record_detail(self, record: dict) -> dict:
        """Full ``ExecutionRecord`` (the listing returns summaries)."""
        res = self.must("GET", f"{INTERNAL}/execution-records/{record['execution_id']}")
        return res.data()

    # ---- generation and retrieval ---------------------------------------

    def generate_intent(self, intent: str, name: str | None = None, *, timeout: float = 60.0) -> HttpResult:
        """Generate a PSOP from an Intent; a real model needs a longer ``timeout`` than the Mock LLM."""
        body = {"intent": intent}
        if name:
            body["name"] = name
        return self.request("POST", f"{EXTERNAL}/intent", api="external", json_body=body, timeout=timeout)

    def search(self, intent: str, top_n: int = 5) -> HttpResult:
        return self.request("POST", f"{EXTERNAL}/search", api="external", json_body={"intent": intent, "top_n": top_n})

    def retrieve_by_intent(self, intent: str) -> HttpResult:
        return self.request("POST", f"{INTERNAL}/retrieve-by-intent", json_body={"user_intent": intent})

    def retrieve_topn(self, intent: str, top_n: int = 3) -> HttpResult:
        return self.request("POST", f"{INTERNAL}/retrieve-topn-by-intent", json_body={"user_intent": intent, "top_n": top_n})

    def external_psop(self, psop_id: str) -> HttpResult:
        return self.request("GET", f"{EXTERNAL}/psop/{psop_id}", api="external")

    def agent_cards(self) -> HttpResult:
        return self.request("GET", f"{INTERNAL}/agent-cards")
