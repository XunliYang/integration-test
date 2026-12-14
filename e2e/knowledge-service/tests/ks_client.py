"""Thin HTTP client for the knowledge-service suite.

One rule governs every method here: it never invents a route. Paths mirror
``backend/src/*/api.py`` exactly, so a failing assertion points at the service
and not at a guess in the test code.
"""
from __future__ import annotations

import json
import os
import secrets
import string
import time
from typing import Any, Iterable

import httpx

API_PREFIX = '/api/knowledge-service/v1'
AUTH_PREFIX = '/api/knowledge-service/v1/auth'

STATUS_INIT = 0
STATUS_UPLOAD_CLOUD_DISK = -1
STATUS_USABLE = 1
STATUS_UPLOAD_FAILURE = 2
DOCUMENT_TERMINAL = (STATUS_USABLE, STATUS_UPLOAD_FAILURE, STATUS_UPLOAD_CLOUD_DISK)


def _pick_proxy(host: str) -> str | None:
    """Resolve the HTTP proxy for one host, without handing NO_PROXY to httpx.

    httpx parses ``NO_PROXY`` itself and rejects perfectly normal entries such as
    ``[::1]`` or ``10.*.*.*`` with ``InvalidURL``, which aborts the run before the
    first request. Resolving the proxy here keeps httpx on the plain path and lets
    the suite work on a proxied corporate host and on ``localhost`` alike.
    """
    no_proxy = ','.join(os.environ.get(name, '') for name in ('no_proxy', 'NO_PROXY'))
    for entry in (part.strip().lower() for part in no_proxy.split(',')):
        if not entry:
            continue
        entry = entry.lstrip('*.')
        if host == entry or host.endswith('.' + entry):
            return None
    for name in ('https_proxy', 'HTTPS_PROXY', 'http_proxy', 'HTTP_PROXY'):
        value = os.environ.get(name, '').strip()
        if value.startswith('http://') or value.startswith('https://'):
            return value
    return None


class KsError(AssertionError):
    """Raised when the service answers with an unexpected status or payload."""


def _suffix(length: int = 6) -> str:
    alphabet = string.ascii_lowercase + string.digits
    return ''.join(secrets.choice(alphabet) for _ in range(length))


def expect(response: httpx.Response, *statuses: int, note: str = '') -> httpx.Response:
    """Assert the status code and, on failure, show the server's own error body."""
    if statuses and response.status_code not in statuses:
        raise KsError(
            f'{note or response.request.method} {response.request.url.path} -> '
            f'{response.status_code}, expected {statuses}: {response.text[:800]}')
    return response


class KnowledgeService:
    def __init__(self, *, base_url: str, api_url: str, username: str, password: str,
                 poll_timeout_s: float = 180.0, run_id: str = '') -> None:
        self.origin = (api_url or base_url).rstrip('/')
        self.origin_is_api = bool(api_url)
        self.poll_timeout_s = float(poll_timeout_s)
        self.run_id = run_id or _suffix(4)
        self.prefix = '' if api_url and api_url.rstrip('/').endswith(API_PREFIX) else API_PREFIX
        parsed = httpx.URL(self.origin)
        host = parsed.host
        # Every unsafe request carries the session cookie, and the service compares the
        # Origin host with the Host header (auth/middleware.py -> sessions.origin_allowed).
        # A browser sends it; a script has to.
        origin_header = f'{parsed.scheme}://{host}' + (f':{parsed.port}' if parsed.port else '')
        self.client = httpx.Client(base_url=self.origin, timeout=60.0, follow_redirects=False,
                                   trust_env=False, proxy=_pick_proxy(host),
                                   headers={'Origin': origin_header,
                                            'Referer': f'{origin_header}/'})
        self.username = username
        self._password = password
        self.embedding_model = ''

    # -- plumbing ---------------------------------------------------------
    def url(self, path: str) -> str:
        return f'{self.prefix}{path}'

    def request(self, method: str, path: str, **kwargs: Any) -> httpx.Response:
        response = self.client.request(method, self.url(path), **kwargs)
        return response

    def get(self, path: str, **kwargs: Any) -> httpx.Response:
        return self.request('GET', path, **kwargs)

    def post(self, path: str, **kwargs: Any) -> httpx.Response:
        return self.request('POST', path, **kwargs)

    def patch(self, path: str, **kwargs: Any) -> httpx.Response:
        return self.request('PATCH', path, **kwargs)

    def put(self, path: str, **kwargs: Any) -> httpx.Response:
        return self.request('PUT', path, **kwargs)

    def delete(self, path: str, **kwargs: Any) -> httpx.Response:
        return self.request('DELETE', path, **kwargs)

    def login(self) -> dict:
        response = self.post('/auth/login', json={'username': self.username,
                                                  'password': self._password})
        expect(response, 200, note='login')
        return self.get('/auth/me').json()

    def close(self) -> None:
        self.client.close()

    def name(self, topic: str) -> str:
        """Owned-resource name: a stable prefix plus a per-run suffix."""
        return f'FIT-{topic}-{self.run_id}-{_suffix(4)}'

    # -- system -----------------------------------------------------------
    def health(self) -> httpx.Response:
        return self.get('/health')

    def system_info(self) -> dict:
        return expect(self.get('/system/info'), 200).json()

    def models_of(self, kind: str) -> Any:
        return expect(self.get(f'/system/{kind}-models'), 200).json()

    def file_size_limits(self, category: int = 1) -> dict:
        return expect(self.get('/system/file-size-limits', params={'category': category}),
                      200).json()

    # -- knowledge bases --------------------------------------------------
    def create_kb(self, name: str, *, kbtype: str = 'document',
                  props: dict | None = None) -> dict:
        payload: dict[str, Any] = {'name': name, 'description': f'created by {self.run_id}'}
        if props:
            payload['props'] = props
        response = expect(self.post('/knowledge-bases', params={'type': kbtype}, json=payload),
                          200, 201, note='create knowledge base')
        body = response.json() if response.content else {}
        kbase_id = body.get('id') or body.get('kbaseId') or ''
        if not kbase_id and response.headers.get('Location'):
            kbase_id = response.headers['Location'].rstrip('/').rsplit('/', 1)[-1]
        if not kbase_id:
            raise KsError(f'create knowledge base returned no id: {response.text[:400]}')
        return {'id': kbase_id, 'name': name, 'type': kbtype, 'location': response.headers.get('Location', '')}

    def get_kb(self, kbase_id: str) -> httpx.Response:
        return self.get(f'/knowledge-bases/{kbase_id}')

    def patch_kb(self, kbase_id: str, **fields: Any) -> httpx.Response:
        return self.patch(f'/knowledge-bases/{kbase_id}', json=fields)

    def list_kbs(self, **params: Any) -> dict:
        return expect(self.get('/knowledge-bases', params=params), 200).json()

    def kb_stats(self, **params: Any) -> dict:
        return expect(self.get('/knowledge-bases/stats', params=params), 200).json()

    def delete_kb(self, kbase_id: str) -> httpx.Response:
        return self.delete(f'/knowledge-bases/{kbase_id}')

    def folders(self, kbase_id: str) -> list:
        """Folders only — the console sends ``type=folder&sort=true`` for the tree."""
        return [row for row in self.list_directories(kbase_id, type='folder', sort='true')
                if row.get('type') == 'folder']

    def delete_kb_cascade(self, kbase_id: str) -> None:
        """Delete the children first, then the base: teardown never relies on a server-side cascade."""
        for document in pluck_rows(self.list_documents(kbase_id, page=1, size=100)):
            self.delete(f"/knowledge-bases/{kbase_id}/documents/{document.get('id')}")
        self.delete_kb(kbase_id)

    # -- directories ------------------------------------------------------
    def list_directories(self, kbase_id: str, **params: Any) -> list:
        body = expect(self.get(f'/knowledge-bases/{kbase_id}/directories', params=params),
                      200).json()
        return _pluck_rows(body)

    def create_directory(self, kbase_id: str, title: str, parent_id: str = '') -> dict:
        # A root-level folder cannot be deleted (directory_service refuses Default and
        # anything without a parent), so a new folder always hangs under Default.
        payload: dict[str, Any] = {'title': title,
                                   'parentId': parent_id or self.default_directory_id(kbase_id)}
        response = expect(self.post(f'/knowledge-bases/{kbase_id}/directories', json=payload),
                          200, 201, note='create directory')
        body = response.json() if response.content else {}
        directory_id = body.get('id') or ''
        if not directory_id and response.headers.get('Location'):
            directory_id = response.headers['Location'].rstrip('/').rsplit('/', 1)[-1]
        return {'id': directory_id, 'title': title, 'body': body,
                'location': response.headers.get('Location', '')}

    def delete_directory(self, kbase_id: str, directory_id: str) -> httpx.Response:
        return self.delete(f'/knowledge-bases/{kbase_id}/directories/{directory_id}')

    # -- documents --------------------------------------------------------
    def list_documents(self, kbase_id: str, **params: Any) -> dict:
        return expect(self.get(f'/knowledge-bases/{kbase_id}/documents', params=params),
                      200).json()

    def support_operators(self, suffix: str, module: str = 'text_split') -> list:
        response = expect(self.get('/operators/available',
                                    params={'module': module, 'format': suffix}), 200)
        body = response.json()
        rows = body.get(suffix) if isinstance(body, dict) else None
        if rows is None and isinstance(body, dict):
            for value in body.values():
                if isinstance(value, list):
                    rows = value
                    break
        return rows or []

    def default_directory_id(self, kbase_id: str) -> str:
        directories = self.list_directories(kbase_id)
        for row in directories:
            if str(row.get('title')) == 'Default':
                return str(row.get('id') or '')
        return str(directories[0].get('id') or '') if directories else ''

    def _split_operator(self, suffix: str) -> dict:
        rows = self.support_operators(suffix)
        chosen = next((row for row in rows if row.get('id') == -1), rows[0] if rows else None)
        if not chosen:
            raise KsError(f'no split operator is registered for .{suffix}')
        return {'operatorId': chosen.get('id'),
                'args': [dict(arg) for arg in chosen.get('args') or []]}

    def upload(self, kbase_id: str, path: str, *, parent_id: str = '') -> dict:
        """Upload exactly the way the console does (see features/knowledge-base/lib/quick-create.ts)."""
        name = os.path.basename(path)
        suffix = name.rsplit('.', 1)[-1].lower() if '.' in name else ''
        metadata = {
            'kType': 'outer-document',
            'kbaseId': str(kbase_id),
            'directoryId': parent_id or self.default_directory_id(kbase_id),
            'splitType': 'system',
            'splitOperator': {suffix: self._split_operator(suffix)},
            'coverFlag': False,
        }
        with open(path, 'rb') as handle:
            files = {'files': (name, handle, 'application/octet-stream')}
            response = expect(self.post(f'/knowledge-bases/{kbase_id}/documents',
                                        files=files,
                                        data={'metadata': json.dumps(metadata)}),
                              200, 201, note=f'upload {name}')
        body = response.json() if response.content else {}
        return {'body': body, 'path': path, 'name': name}

    def find_document(self, kbase_id: str, name: str) -> dict | None:
        """The listing identifies a document by ``title``; ``name`` is kept as a fallback."""
        for document in pluck_rows(self.list_documents(kbase_id, page=1, size=100)):
            if name in (document.get('title'), document.get('name'), document.get('fileName')):
                return document
        return None

    def move_documents(self, kbase_id: str, document_ids: Iterable[str],
                       parent_id: str) -> httpx.Response:
        return self.patch(f'/knowledge-bases/{kbase_id}/documents',
                          json={'ids': list(document_ids), 'parentId': parent_id})

    def wait_document(self, kbase_id: str, name: str, *, timeout_s: float | None = None) -> dict:
        """Poll until the document leaves the init state; no bare sleep anywhere."""
        deadline = time.monotonic() + float(timeout_s or self.poll_timeout_s)
        last: dict = {}
        while time.monotonic() < deadline:
            document = self.find_document(kbase_id, name)
            if document:
                last = document
                status = document.get('status')
                if status in DOCUMENT_TERMINAL:
                    return document
            time.sleep(1.0)
        raise KsError(f'document {name} did not reach a terminal status within '
                      f'{timeout_s or self.poll_timeout_s}s; last={last}')

    def document_chunks(self, kbase_id: str, document_id: str, **params: Any) -> dict:
        return expect(self.get(f'/knowledge-bases/{kbase_id}/documents/{document_id}/chunks',
                               params=params), 200).json()

    def kbase_chunks(self, kbase_id: str, **params: Any) -> dict:
        return expect(self.get(f'/knowledge-bases/{kbase_id}/chunks', params=params),
                      200).json()

    def document_content(self, kbase_id: str, document_id: str) -> httpx.Response:
        return self.get(f'/knowledge-bases/{kbase_id}/documents/{document_id}/content')

    # -- retrieval --------------------------------------------------------
    def retrieve(self, question: str, base_ids: Iterable[str], *, retrieve_type: int = 0,
                 top_k: int = 8, priority: int = 10) -> list:
        payload = {'question': question, 'type': retrieve_type,
                   'bases': [{'baseList': list(base_ids), 'priority': priority,
                              'top_k': top_k}]}
        if self.embedding_model:
            payload['model'] = self.embedding_model
        return expect(self.post('/retrieval', json=payload), 200).json()


def _pluck_rows(body: Any) -> list:
    """Unwrap the envelope the service uses for collection endpoints."""
    if isinstance(body, list):
        return body
    if isinstance(body, dict):
        for key in ('records', 'rows', 'items', 'list', 'data', 'directories'):
            value = body.get(key)
            if isinstance(value, list):
                return value
    return []


def pluck_rows(body: Any) -> list:
    return _pluck_rows(body)


def first_model_name(payload: Any) -> str:
    """The option lists are consumed by the canvas; only their name matters here."""
    for row in _pluck_rows(payload):
        if isinstance(row, dict):
            for key in ('name', 'modelName', 'label', 'value', 'model'):
                if row.get(key):
                    return str(row[key])
        elif isinstance(row, str) and row:
            return row
    return ''


def chunk_text(chunk: dict) -> str:
    for key in ('content', 'text', 'chunkContent', 'pageContent'):
        value = chunk.get(key)
        if isinstance(value, str):
            return value
    return ''

def flatten_hits(result: Any) -> list:
    """``/retrieval`` answers ``[{baseName, docs: [{chunkId, content, score, metadata}]}]``.

    Callers think in chunks, so the groups are flattened here and the base name is
    kept on every item for the source assertions.
    """
    if isinstance(result, dict):
        result = [result]
    hits: list = []
    for group in result or []:
        if not isinstance(group, dict):
            continue
        base_name = group.get('baseName')
        docs = group.get('docs') or group.get('documents') or []
        for doc in docs:
            if isinstance(doc, dict):
                hits.append({**doc, 'baseName': base_name})
    return hits
