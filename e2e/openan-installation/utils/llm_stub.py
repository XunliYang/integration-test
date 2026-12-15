"""OpenAI-compatible LLM stub of the LLM reconfiguration cases.

The stub answers chat completions and embeddings with a fixed body, records the model name and the bearer key of every
request, and answers 401 to a key that is not on its accept list. A case deploys the stack against the stub with one key,
moves the stack to another key through the installer's own procedure, drops the first key from the accept list and asks
registry-center for a semantic query: the key and model the stub then receives are the ones the running service holds.

Endpoints: POST /v1/chat/completions, POST /v1/embeddings, POST /__control, GET /__log, GET /health.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from utils.shell import EVIDENCE_DIR

PACKAGE_DIR = Path(__file__).resolve().parents[1]
STUB_PORT = int(os.getenv("OPENAN_INSTALL_LLM_STUB_PORT", "18995"))
#: Address the deployed Pods use to reach the test host; empty means the cluster cases skip.
#: Read when it is used: the suite loads .env after this module is imported.
STUB_HOST_SETTING = "OPENAN_INSTALL_LLM_STUB_HOST"


def stub_host() -> str:
    """The address the deployed Pods use to reach the stub on the test host; empty when it is not configured."""
    return os.getenv(STUB_HOST_SETTING, "").strip()
CHAT_ANSWER = "No registered agent matches the task."
#: registry-center asks the chat model to select agents and accepts only a JSON array as the answer.
SELECTION_PROMPT = "agent selection assistant"
SELECTION_ANSWER = "[]"
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def _answer(body: dict) -> str:
    """The answer to a chat request: an empty selection for an agent selection request, the fixed text otherwise."""
    messages = body.get("messages") or []
    text = " ".join(str(message.get("content") or "") for message in messages if isinstance(message, dict))
    return SELECTION_ANSWER if SELECTION_PROMPT in text else CHAT_ANSWER


class _State:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.records: list[dict] = []
        self.accept: list[str] = []
        self.sequence = 0

    def note(self, path: str, model, key: str) -> int:
        with self.lock:
            self.sequence += 1
            self.records.append({"seq": self.sequence, "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                                 "path": path, "model": model, "key": key})
            return self.sequence

    def accepts(self, key: str) -> bool:
        with self.lock:
            return not self.accept or key in self.accept

    def control(self, body: dict) -> dict:
        with self.lock:
            if body.get("clear"):
                self.records = []
            if "accept" in body:
                self.accept = list(body["accept"])
            return {"accept": list(self.accept), "records": len(self.records)}


STATE = _State()


def serve(host: str, port: int) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt, *args):
            return

        def _send(self, status: int, body: dict) -> None:
            data = json.dumps(body).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.path == "/health":
                return self._send(200, {"status": "ok"})
            if self.path == "/__log":
                with STATE.lock:
                    return self._send(200, {"records": list(STATE.records)})
            self._send(404, {"error": {"message": "not found"}})

        def do_POST(self):
            length = int(self.headers.get("Content-Length") or 0)
            try:
                body = json.loads(self.rfile.read(length) or b"{}")
            except ValueError:
                return self._send(400, {"error": {"message": "invalid JSON"}})
            if self.path == "/__control":
                return self._send(200, STATE.control(body))
            if self.path not in ("/v1/chat/completions", "/v1/embeddings"):
                return self._send(404, {"error": {"message": "not found"}})
            key = (self.headers.get("Authorization") or "").removeprefix("Bearer ").strip()
            STATE.note(self.path, body.get("model"), key)
            if not STATE.accepts(key):
                return self._send(401, {"error": {"message": "invalid api key", "type": "invalid_request_error"}})
            if self.path == "/v1/chat/completions":
                content = _answer(body)
                return self._send(200, {
                    "id": "chatcmpl-e2e-stub", "object": "chat.completion", "created": int(time.time()),
                    "model": body.get("model"), "choices": [{"index": 0, "finish_reason": "stop",
                                                             "message": {"role": "assistant", "content": content}}],
                    "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}})
            self._send(200, {"object": "list", "model": body.get("model"),
                             "data": [{"object": "embedding", "index": 0, "embedding": [0.0] * 8}],
                             "usage": {"prompt_tokens": 1, "total_tokens": 1}})

    return ThreadingHTTPServer((host, port), Handler)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, required=True)
    args = parser.parse_args(argv)
    server = serve(args.host, args.port)
    print(f"llm-stub listening on {args.host}:{args.port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


class LlmStub:
    """The stub as a test sees it: started as a process of this host, controlled over HTTP."""

    def __init__(self, port: int = STUB_PORT):
        self.port = port
        self.process: subprocess.Popen | None = None
        self.log = EVIDENCE_DIR / f"llm-stub-{port}.log"

    @property
    def local_base(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    def chat_url(self, host: str | None = None) -> str:
        """Chat-completions URL as the deployed services reach it (``host`` defaults to the configured stub host)."""
        return f"http://{host or stub_host()}:{self.port}/v1/chat/completions"

    def start(self) -> "LlmStub":
        EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
        # The log handle stays open for the lifetime of the process.
        self._log_handle = self.log.open("w", encoding="utf-8")
        self.process = subprocess.Popen(
            [sys.executable, "-m", "utils.llm_stub", "--port", str(self.port)], cwd=str(PACKAGE_DIR),
            env={**os.environ, "PYTHONPATH": str(PACKAGE_DIR), "PYTHONUNBUFFERED": "1"},
            stdout=self._log_handle, stderr=subprocess.STDOUT)
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            try:
                with _OPENER.open(f"{self.local_base}/health", timeout=2) as response:
                    if response.status == 200:
                        return self
            except (OSError, ValueError):
                time.sleep(0.3)
        raise RuntimeError(f"the LLM stub did not start on port {self.port}; see {self.log}")

    def stop(self) -> None:
        if self.process is not None:
            if self.process.poll() is None:
                self.process.terminate()
                try:
                    self.process.wait(10)
                except subprocess.TimeoutExpired:
                    self.process.kill()
            self.process = None
        if getattr(self, "_log_handle", None) is not None:
            self._log_handle.close()
            self._log_handle = None

    def _call(self, method: str, path: str, body: dict | None = None) -> dict:
        data = json.dumps(body).encode("utf-8") if body is not None else None
        request = urllib.request.Request(f"{self.local_base}{path}", data=data, method=method,
                                         headers={"Content-Type": "application/json"})
        with _OPENER.open(request, timeout=30) as response:
            return json.loads(response.read() or b"{}")

    def accept(self, *keys: str, clear: bool = False) -> None:
        """Set the keys the stub answers; with ``clear`` the request log starts empty."""
        self._call("POST", "/__control", {"accept": list(keys), "clear": clear})

    def records(self, after: int = 0) -> list[dict]:
        return [record for record in self._call("GET", "/__log")["records"] if record["seq"] > after]

    def keys(self, after: int = 0) -> set[str]:
        return {record["key"] for record in self.records(after)}

    def models(self, after: int = 0) -> set:
        return {record["model"] for record in self.records(after)}


if __name__ == "__main__":
    sys.exit(main())
