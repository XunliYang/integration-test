"""Session client, owned-resource factories and teardown for the FIT suite.

Two invariants keep a pre-populated environment safe:

* every resource this suite creates carries the ``FIT-`` prefix and the
  run id, and
* teardown deletes a resource only after re-checking both, so a mis-filled
  environment variable can never turn into "delete someone else's data".
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from ks_client import (  # noqa: E402  (path juggling above is deliberate)
    KnowledgeService, KsError, expect, first_model_name, pluck_rows, _suffix,
)

FIXTURES = HERE.parent / 'fixtures'
OWNED_PREFIX = 'FIT-'


def _require(name: str) -> str:
    value = os.environ.get(name, '').strip()
    if not value:
        pytest.exit(f'{name} is not set; export it (see e2e/.env.template) before running', returncode=2)
    return value


@pytest.fixture(scope='session')
def run_id() -> str:
    return os.environ.get('KS_RUN_ID', '').strip() or os.urandom(2).hex()


@pytest.fixture(scope='session')
def ks(run_id: str) -> KnowledgeService:
    base_url = os.environ.get('KS_BASE_URL', '').strip()
    api_url = os.environ.get('KS_API_URL', '').strip()
    if not base_url and not api_url:
        pytest.exit('neither KS_BASE_URL nor KS_API_URL is set; see e2e/.env.template', returncode=2)
    service = KnowledgeService(
        base_url=base_url or api_url,
        api_url=api_url,
        username=os.environ.get('KS_ADMIN_USERNAME', '').strip(),
        password=os.environ.get('KS_ADMIN_PASSWORD', ''),
        poll_timeout_s=float(os.environ.get('KS_POLL_TIMEOUT_S', '180')),
        run_id=run_id,
    )
    if os.environ.get('AUTH_MODE', 'local') == 'local':
        _require('KS_ADMIN_USERNAME')
        _require('KS_ADMIN_PASSWORD')
        service.login()
    expect(service.health(), 200, note='health check before the suite starts')
    yield service
    service.close()


@pytest.fixture(scope='session')
def embedding_model(ks: KnowledgeService) -> str:
    """Name of the Embedding model ingestion uses; recorded so retrieval can reuse it."""
    name = first_model_name(ks.models_of('embedding'))
    if not name:
        pytest.exit('no Embedding model is registered; ingestion cannot run without one', returncode=2)
    ks.embedding_model = name
    return name


@pytest.fixture(scope='session')
def fixture_dir() -> Path:
    if not (FIXTURES / 'sentinel.md').exists():
        pytest.exit(f'fixtures are missing under {FIXTURES}; run python3 fixtures/make_fixtures.py',
                    returncode=2)
    return FIXTURES


def _bindable_document_base(item: dict) -> bool:
    """A base whose storage is a document table.

    The listing reports ``type=document`` for a graph-backed base too, while
    ``POST /workflows`` refuses that one with 422 ``unsupported_knowledge_base_type``;
    the ``tableName`` prefix is the field that agrees with the service.
    """
    table = str(item.get('tableName') or '')
    return bool(table) and item.get('type') != 'structured' and not table.startswith('graph_')


@pytest.fixture(scope='session')
def published_flow(ks: KnowledgeService, embedding_model: str, fixture_dir: Path) -> str:
    """A workflow id that answers ``POST /query``.

    The chat and parallel-chat cases need a *published* retrieval flow. Borrowing one
    from the environment made them un-runnable on a stack where nobody had published
    anything, so the fixture publishes its own when the stack has none and removes it
    again afterwards. An ambient flow is preferred and is never modified.
    """
    def ambient_published() -> list[str]:
        body = expect(ks.get('/workflows', params={'page': 1, 'size': 50}), 200).json()
        return [row['workFlowId'] for row in pluck_rows(body) if str(row.get('publishType')) == '1']

    existing = ambient_published()
    if existing:
        yield existing[0]
        return

    base = ks.create_kb(ks.name('chat'), props={'embeddingModel': embedding_model})
    workflow_id = f'FIT_{ks.run_id}_flow_{_suffix()}'
    published = False
    try:
        ks.wait_document(base['id'], ks.upload(base['id'], str(fixture_dir / 'sentinel.md'))['name'])
        options = expect(ks.get('/workflows/knowledge-bases'), 200).json()
        bound = next((item for group in ('running', 'dev')
                      for item in (options.get(group) or [])
                      if _bindable_document_base(item) and item.get('name') == base['name']), None)
        if bound is None:
            pytest.skip('the base just created is not offered for workflow binding')
        body = {'name': f'FIT {workflow_id}', 'workFlowId': workflow_id, 'template': 'Sequential',
                'knowledgeType': 'knowledgeBase',
                'description': 'created by the FIT suite; safe to delete',
                'boundInfo': {'running': [], 'dev': [bound]}}
        expect(ks.post('/workflows', json=body), 201, note='POST /workflows')
        expect(ks.post(f'/workflows/{workflow_id}/publication',
                       headers={'auto-install': 'true'}), 201, note='publish workflow')
        published = True
        yield workflow_id
    finally:
        if published:
            try:
                ks.delete(f'/workflows/{workflow_id}/publication')
            except Exception as error:  # noqa: BLE001 - teardown must not mask the verdict
                print(f'[teardown] withdraw {workflow_id}: {error}')
        try:
            ks.delete(f'/workflows/{workflow_id}')
        except Exception as error:  # noqa: BLE001
            print(f'[teardown] workflow {workflow_id} left behind: {error}')
        try:
            detail = ks.get_kb(base['id'])
            name = (detail.json() or {}).get('name', '') if detail.content else ''
            if name.startswith(OWNED_PREFIX) and ks.run_id in name:
                ks.delete_kb_cascade(base['id'])
            else:
                print(f'[teardown] skip base {base["id"]}: name {name!r} is not owned by this run')
        except Exception as error:  # noqa: BLE001
            print(f'[teardown] base {base["id"]} left behind: {error}')


@pytest.fixture
def kb_factory(ks: KnowledgeService, embedding_model: str):
    """Create owned knowledge bases and delete them again, documents first."""
    created: list[str] = []

    def factory(topic: str = 'kb', **kwargs) -> dict:
        name = ks.name(topic)
        props = kwargs.pop('props', {'embeddingModel': embedding_model})
        base = ks.create_kb(name, props=props, **kwargs)
        created.append(base['id'])
        return base

    yield factory

    for kbase_id in created:
        try:
            detail = ks.get_kb(kbase_id)
            name = (detail.json() or {}).get('name', '') if detail.content else ''
            if not (name.startswith(OWNED_PREFIX) and ks.run_id in name):
                print(f'[teardown] skip {kbase_id}: name {name!r} is not owned by this run')
                continue
            ks.delete_kb_cascade(kbase_id)
        except Exception as error:  # noqa: BLE001 - teardown must never mask the verdict
            print(f'[teardown] knowledge base {kbase_id} left behind: {error}')


@pytest.fixture
def kb(kb_factory) -> dict:
    return kb_factory('kb')


@pytest.fixture
def sentinel_kb(ks: KnowledgeService, kb_factory, fixture_dir: Path) -> dict:
    """A knowledge base holding fixtures/sentinel.md at status 1."""
    base = kb_factory('doc')
    ks.upload(base['id'], str(fixture_dir / 'sentinel.md'))
    document = ks.wait_document(base['id'], 'sentinel.md')
    if document.get('status') != 1 or not document.get('chunkCount'):
        raise KsError(f'sentinel document is not usable: {document}')
    return {'kb': base, 'document': document, 'fixture': fixture_dir / 'sentinel.md'}


# ----------------------------------------------------------------------
# Failure archive: a failed case leaves the evidence needed to triage it
# without re-running the suite by hand.
# ----------------------------------------------------------------------

def pytest_exception_interact(node, call, report) -> None:
    if report.when != 'call':
        return
    directory = Path(os.environ.get('KS_REPORT_DIR', 'reports')) / 'failures'
    try:
        directory.mkdir(parents=True, exist_ok=True)
        payload = [
            f'case: {node.name}',
            f'outcome: {report.outcome}',
            f'reason: {report.longrepr}',
            '',
            repr(call.excinfo.value) if call.excinfo else '',
            '',
        ]
        captured = getattr(report, 'capstdout', '') or ''
        if captured:
            payload.extend(['--- captured stdout ---', captured])
        (directory / f'{node.name}.txt').write_text('\n'.join(payload), encoding='utf-8')
    except Exception as error:  # noqa: BLE001 - never fail a run because archiving failed
        print(f'[archive] could not write the failure report: {error}')


@pytest.fixture(scope='session')
def case_notes() -> dict:
    """Scratch space for evidence a later step needs (ids, digests, payloads)."""
    return {}
