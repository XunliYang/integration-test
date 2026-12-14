from __future__ import annotations

import json
import threading

import httpx


class HttpError(RuntimeError):
    """The HTTP transport itself failed (no response was received)."""


class HttpResult:
    """One HTTP response: status, raw body, parsed JSON and lower-cased headers."""

    def __init__(self, status: int, body: str, headers: dict[str, str]):
        self.status = status
        self.body = body
        self.headers = headers

    @property
    def json(self):
        if not self.body:
            return None
        try:
            return json.loads(self.body)
        except ValueError:
            return None

    def envelope(self, key: str = "data"):
        """The center/registry JSON envelope; fails the test when the body is not an object."""
        payload = self.json
        if not isinstance(payload, dict):
            raise AssertionError(f"expected a JSON object, got HTTP {self.status}: {self.body[:300]}")
        return payload

    def data(self, key: str = "data"):
        return self.envelope()[key]

    def header(self, name: str) -> str | None:
        return self.headers.get(name.lower())

    def __repr__(self) -> str:  # pragma: no cover - diagnostics only
        return f"HttpResult(status={self.status}, body={self.body[:120]!r})"


_clients: dict[bool, httpx.Client] = {}
_lock = threading.Lock()


def _client(verify_tls: bool) -> httpx.Client:
    """One shared sync client per TLS mode (connection reuse across calls)."""
    with _lock:
        client = _clients.get(verify_tls)
        if client is None:
            client = httpx.Client(verify=verify_tls, follow_redirects=True)
            _clients[verify_tls] = client
        return client


def _headers_dict(response: httpx.Response) -> dict[str, str]:
    return {k.lower(): v for k, v in response.headers.items()}


def request(
    method: str,
    url: str,
    *,
    json_body=None,
    headers: dict[str, str] | None = None,
    params: dict | None = None,
    timeout: float = 60.0,
    verify_tls: bool = False,
) -> HttpResult:
    """Run one HTTP call and return the parsed response.

    ``verify_tls=False`` matches the repo-wide ``curl -k`` convention for the
    self-signed certificates of test deployments.
    """
    try:
        response = _client(verify_tls).request(
            method, url, json=json_body, headers=headers, params=params, timeout=timeout,
        )
    except httpx.HTTPError as exc:
        raise HttpError(f"{method} {url} failed: {exc}") from exc
    return HttpResult(response.status_code, response.text, _headers_dict(response))


class _Streaming:
    """Context manager: opens an SSE request and closes the client afterwards."""

    def __init__(self, method: str, url: str, *, headers, params, json_body, read_timeout: float, verify_tls: bool):
        self._args = (method, url, headers, params, json_body)
        self._read_timeout = read_timeout
        self._verify_tls = verify_tls
        self._client: httpx.Client | None = None
        self._context = None

    def __enter__(self) -> httpx.Response:
        method, url, headers, params, json_body = self._args
        self._client = httpx.Client(
            verify=self._verify_tls, follow_redirects=True,
            timeout=httpx.Timeout(30.0, read=self._read_timeout),
        )
        self._context = self._client.stream(method, url, headers=headers, params=params, json=json_body)
        return self._context.__enter__()

    def __exit__(self, *exc) -> None:
        try:
            if self._context is not None:
                self._context.__exit__(*exc)
        finally:
            if self._client is not None:
                self._client.close()


def stream(
    method: str,
    url: str,
    *,
    headers: dict[str, str] | None = None,
    params: dict | None = None,
    json_body=None,
    read_timeout: float = 300.0,
    verify_tls: bool = False,
) -> _Streaming:
    """Open a streaming request (SSE).

    The caller iterates ``response.iter_lines()`` inside the ``with`` block;
    the read timeout bounds the wait between two chunks, so an idle stream
    (heartbeats) never hangs the suite.
    """
    return _Streaming(method, url, headers=headers, params=params, json_body=json_body,
                      read_timeout=read_timeout, verify_tls=verify_tls)
