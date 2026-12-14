# Knowledge Service — executable test suite

Script-executable automation for `docs/plans/26-winter/knowledge-service-test-plan.md`.
Every test maps to one CSV row: the case id is the first token of the test docstring
(`[FIT-knowledge-service-doc-001]`), and the markers mirror the case priority.

## Layout

```
e2e/
  .env.template               environment contract (§6.4 of the plan)
  knowledge-service/
    run_smoke.sh              liveness and option lists, no data created
    run_fit.sh                integration correctness (P0 + P1 by default)
    run_sit.sh                deployment layer on a Compose project it owns
    pytest.ini                markers: p0 / p1 / p2 / sit + feature / components / execution
    requirements.txt          pytest + httpx only
    fixtures/
      make_fixtures.py        regenerates every fixture, standard library only
      sentinel.md ...         one file per supported format
    tests/
      ks_client.py            HTTP client; one method per route read from backend/src
      conftest.py             session login, owned-resource factories, teardown
      test_smoke.py           option lists the canvas needs (one liveness test)
      test_knowledge_base.py  create / read / list / rename / delete
      test_directories.py     tree, rename, move, non-cascading delete
      test_documents.py       ingest, merged-cell docx, chunk paging, keyword search
      test_formats.py         six-format matrix, operator catalogue and template
      test_retrieval.py       vector and keyword retrieval, top_k, baseList
      test_workflow.py        retrieval workflow create, canvas, publish, export
      test_chat.py            streamed and buffered answers, query traces
      test_models.py          model registry, probe, enable toggle
      test_graph.py           ontology lifecycle, extraction contract, graph query/export
      test_perf.py            five-way concurrency on ingest, chat and retrieval
      test_observability.py   task centre, task groups, request id
      test_deploy.py          SIT: cold start, volume persistence
```

Cases are grouped by priority and by execution layer: `execution('smoke')` for the fast
lifecycle, model and observability cases; `execution('full')` for anything that ingests a
document or answers a question; `execution('slow')` for the three concurrency cases.
The layer is metadata, not a CLI filter: pytest cannot select an argument-style marker
(`-m execution('smoke')` matches nothing), so a layer run is expressed by priority
(`-m p0`, `-m p2`) or by path (`pytest tests/test_smoke.py`).

## Running

```bash
cp e2e/.env.template e2e/.env      # fill in KS_ADMIN_USERNAME / KS_ADMIN_PASSWORD
python3 -m pip install -r e2e/knowledge-service/requirements.txt

e2e/knowledge-service/run_smoke.sh                 # seconds, creates nothing
e2e/knowledge-service/run_fit.sh                   # P0 + P1
KS_MARKERS="p0 or p1 or p2" e2e/knowledge-service/run_fit.sh   # add the P2 cases
e2e/knowledge-service/run_fit.sh -k retrieval      # single topic while debugging

KS_COMPOSE_FILE=../knowledge-service-main/deploy/docker-compose.yml \
  e2e/knowledge-service/run_sit.sh                 # destructive: owns its own Compose project
```

## Rules the suite enforces

* **Owned resources only.** Everything created here is named `FIT-<topic>-<run>-<suffix>`.
  Teardown re-checks the prefix and the run id before deleting, and deletes documents
  before the knowledge base, because a non-empty base refuses deletion.
* **Pre-existing data is read-only.** The environment may already hold resources this
  suite did not create; it reads them and never mutates or deletes them.
* **No bare sleeps.** State transitions are polled through the API with
  `KS_POLL_TIMEOUT_S` as the ceiling.
* **No credentials in artefacts.** The account comes from the environment only; reports
  and fixtures never carry it.
* **No GUI.** Every case drives the HTTP API, so any client that reaches the deployment —
  `curl`, a runner in CI, a reviewer on a laptop — reproduces the same verdict.

## Fixtures

`fixtures/make_fixtures.py` writes all of them with the standard library: the text
formats directly, and `report.docx` (merged-cell table), `large.docx` (~300 KB),
`table.xlsx`, `slides.pptx`, `manual.pdf` as hand-built OOXML/PDF packages. They are
deterministic, so a regenerated tree produces no diff.

## Environment

See `e2e/.env.template`. `KS_LOG_FILE` is optional and only needed by the
log-correlation case; without it that single step is skipped with an explicit message.

The chat and parallel-chat cases need a published retrieval workflow. When the deployment
has none, the suite publishes its own for the session and withdraws and deletes it again
afterwards, so the suite runs on a fresh stack instead of depending on ambient state. The
graph cases are the exception: they need a knowledge base whose extraction actually
succeeded, which the shipped deployment cannot produce, so they skip with the reason on
record.
