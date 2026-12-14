# Observability Center Automated Tests

This directory is the automated test package for the `observability-center` module (profile: **js + python**), verifying the frontend plugin modules (config, obs-api, obs-adapter, token-attrs, metric-map, i18n) and the query-service HTTP API.

> Note: Frontend tests are unit/integration tests run with `node` (no Vitest dependency); query-service tests are integration tests that require a running backend service.

## Test scope

| Case ID | What it verifies | Type | Priority | Status |
| --- | --- | --- | --- | --- |
| FIT-observability-center-config-001 | Config disabled when nothing configured | Functional Test | P0 | ✅ stable |
| FIT-observability-center-config-002 | Config enabled with empty baseUrl (same-origin) | Functional Test | P0 | ✅ stable |
| FIT-observability-center-config-003 | Config trims trailing slash from baseUrl | Functional Test | P1 | ✅ stable |
| FIT-observability-center-config-004 | Config query param overrides global and runtime | Functional Test | P1 | ✅ stable |
| FIT-observability-center-config-005 | Config limit clamped to 1..100 | Functional Test | P1 | ✅ stable |
| FIT-observability-center-config-006 | Config legacy DATA_URL non-JSON enables direct | Functional Test | P2 | ✅ stable |
| FIT-observability-center-config-007 | Config legacy DATA_URL .json stays disabled | Functional Test | P2 | ✅ stable |
| FIT-observability-center-obs-api-001 | ObsAPI joinUrl concatenates correctly | Functional Test | P1 | ✅ stable |
| FIT-observability-center-obs-api-002 | ObsAPI createObsClient calls health endpoint | Functional Test | P0 | ✅ stable |
| FIT-observability-center-obs-api-003 | ObsAPI listWorkflows sends POST with body | Functional Test | P1 | ✅ stable |
| FIT-observability-center-obs-api-004 | ObsAPI throws ApiError on non-2xx | Exception Test | P1 | ✅ stable |
| FIT-observability-center-obs-api-005 | ObsAPI anyValue converts OTLP AnyValue | Functional Test | P1 | ✅ stable |
| FIT-observability-center-obs-api-006 | ObsAPI attrsToObject converts KeyValue array | Functional Test | P2 | ✅ stable |
| FIT-observability-center-obs-adapter-001 | ObsAdapter buildTask maps spans | Functional Test | P0 | ✅ stable |
| FIT-observability-center-obs-adapter-002 | ObsAdapter buildListTask produces rows | Functional Test | P1 | ✅ stable |
| FIT-observability-center-obs-adapter-003 | ObsAdapter buildListMeta aggregates | Functional Test | P1 | ✅ stable |
| FIT-observability-center-obs-adapter-004 | ObsAdapter buildCharts produces charts | Functional Test | P1 | ✅ stable |
| FIT-observability-center-obs-adapter-005 | ObsAdapter parsePoints parses Prometheus | Functional Test | P2 | ✅ stable |
| FIT-observability-center-obs-adapter-006 | ObsAdapter inferMetricType deduces type | Functional Test | P2 | ✅ stable |
| FIT-observability-center-token-attrs-001 | TokenAttrs hasTokenUsage detects tokens | Functional Test | P1 | ✅ stable |
| FIT-observability-center-token-attrs-002 | TokenAttrs getTokenTotal sums tokens | Functional Test | P1 | ✅ stable |
| FIT-observability-center-token-attrs-003 | TokenAttrs isTokenCardKey identifies keys | Functional Test | P2 | ✅ stable |
| FIT-observability-center-metric-map-001 | MetricMap resolve histogram for duration | Functional Test | P1 | ✅ stable |
| FIT-observability-center-metric-map-002 | MetricMap resolve line for counter | Functional Test | P1 | ✅ stable |
| FIT-observability-center-metric-map-003 | MetricMap unsupported for unknown | Functional Test | P2 | ✅ stable |
| FIT-observability-center-metric-map-004 | MetricMap metricAvailability per metric | Functional Test | P2 | ✅ stable |
| FIT-observability-center-i18n-001 | I18n t returns Chinese for zh locale | Functional Test | P1 | ✅ stable |
| FIT-observability-center-i18n-002 | I18n t falls back to English then key | Functional Test | P2 | ✅ stable |
| FIT-observability-center-i18n-003 | I18n hasText returns true for keys | Functional Test | P2 | ✅ stable |
| FIT-observability-center-query-service-001 | Query-service healthz returns ready | Functional Test | P0 | ✅ stable |
| FIT-observability-center-query-service-002 | Query-service list workflows returns items | Functional Test | P0 | ✅ stable |
| FIT-observability-center-query-service-003 | Query-service get workflow detail | Functional Test | P1 | ✅ stable |
| FIT-observability-center-query-service-004 | Query-service get trace returns OTLP | Functional Test | P1 | ✅ stable |
| FIT-observability-center-query-service-005 | Query-service get logs returns items | Functional Test | P1 | ✅ stable |
| FIT-observability-center-query-service-006 | Query-service get metrics returns signals | Functional Test | P1 | ✅ stable |
| FIT-observability-center-query-service-007 | Query-service 404 for nonexistent runId | Exception Test | P2 | ✅ stable |
| FIT-observability-center-query-service-008 | Query-service 400 for invalid query | Exception Test | P2 | ✅ stable |

### By test file

| File | Covered case IDs | Description |
| --- | --- | --- |
| `frontend/config.test.mjs` | config-001..007 | Config resolution: runtime file, global, query param, legacy DATA_URL, limit clamping |
| `frontend/obs-api.test.mjs` | obs-api-001..006 | HTTP client: joinUrl, createObsClient, request, ApiError, anyValue, attrsToObject |
| `frontend/obs-adapter.test.mjs` | obs-adapter-001..006 | Adapter: buildTask, buildListTask, buildListMeta, buildCharts, parsePoints, inferMetricType |
| `frontend/token-attrs.test.mjs` | token-attrs-001..003 | Token usage: hasTokenUsage, getTokenTotal, isTokenCardKey |
| `frontend/metric-map.test.mjs` | metric-map-001..004 | Metric mapping: resolveMetricCharts, metricAvailability |
| `frontend/i18n.test.mjs` | i18n-001..003 | I18n: t(), hasText(), locale detection and fallback |
| `frontend/prom-query.test.mjs` | prom-query-001..015 | Prom-query: fetchSeries, fetchWorkflowDuration/Count, fetchStepDuration/Count, fetchClientOperation/Streaming, fetchTaskDuration/Count, fetchNegotiationRounds/Count, fetchNotificationCount, fetchAuthorizationPreauthorizeCount, fetchSubstepDuration |
| `frontend/format.test.mjs` | format-001..010 | Format: pad2, fmtTime, fmtClockMs, fmtAgo, fmtMs, fmtValue, fmtChartNum, shortAttrKey, agentStats |
| `frontend/net-error.test.mjs` | net-error-001..004 | Net-error: explainNetworkError, summarizeNetworkError |
| `frontend/span.test.mjs` | span-001..003 | Span: buildSpanTree parent-child, sorting, orphans |
| `frontend/urls.test.mjs` | urls-001..004 | URLs: resolveLangfuseUrl, resolveGrafanaUrl, resolvePrometheusUrl, resolveDataUrl |
| `query-service/test_health.py` | query-service-001 | healthz endpoint |
| `query-service/test_workflows.py` | query-service-002, 007, 008 | List workflows, 404, 400 |
| `query-service/test_detail.py` | query-service-003..006 | Workflow detail, trace, logs, metrics |

## Directory structure

```text
e2e/observability-center/
├── frontend/                     # JS tests (node .test.mjs, no framework dependency)
│   ├── config.test.mjs
│   ├── obs-api.test.mjs
│   ├── obs-adapter.test.mjs
│   ├── token-attrs.test.mjs
│   ├── metric-map.test.mjs
│   ├── i18n.test.mjs
│   ├── prom-query.test.mjs
│   ├── format.test.mjs
│   ├── net-error.test.mjs
│   ├── span.test.mjs
│   ├── urls.test.mjs
│   ├── run-all.mjs                # runs all frontend tests sequentially
│   └── .gitignore
├── query-service/                # Python tests (pytest + httpx)
│   ├── conftest.py                # fixtures: client, skip-if-no-service
│   ├── test_health.py
│   ├── test_workflows.py
│   └── test_detail.py
└── README.md                      # this file
```

## fixtures / test data

1. **Frontend tests**: mock `window`, `globalThis`, `document`, `fetch` objects are set up inline in each test file; no external data files needed.
2. **Query-service tests**: a running `observability-query-service` instance; the service address is read from `OBS_QUERY_SERVICE_URL`. If not set, query-service tests are skipped automatically.

## Environment variables

All loaded from the repo-root `e2e/.env.template` (copy it to `.env` locally for use; **never commit `.env` to git — it must be in `.gitignore`**):

```bash
# Observability Center query-service
OBS_QUERY_SERVICE_URL=http://127.0.0.1:8080
```

| Variable | Purpose | Default behavior |
| --- | --- | --- |
| `OBS_QUERY_SERVICE_URL` | Query-service base URL for integration tests | If empty, all query-service tests are skipped |

## Cross-component topology

All cases are single-component (`Component Deps = n/a`); no cross-service orchestration is required.

## Suite lifecycle

**Frontend tests** (no setup/teardown needed):
- Each test file sets up its own mock globals (`window`, `globalThis`, `document`) inline.
- No shared mutable state between tests.

**Query-service tests**:
- Setup: ensure `observability-query-service` is running at `OBS_QUERY_SERVICE_URL`.
- Readiness: `conftest.py` polls `/healthz` before the suite starts; if unreachable, all tests skip.
- Teardown: no resources to clean up (read-only API).

## Running

### Frontend tests (node, no framework)

```bash
# all frontend tests
node e2e/observability-center/frontend/run-all.mjs

# single module
node e2e/observability-center/frontend/config.test.mjs
```

### Query-service tests (pytest)

```bash
# all query-service tests
cd e2e/observability-center/query-service && pytest -q

# local self-check (skip if no service running)
pytest e2e/observability-center/query-service/ -q

# filter by case ID
pytest e2e/observability-center/query-service/ -k "query_service_001"
```

### Run all

```bash
node e2e/observability-center/frontend/run-all.mjs && \
  pytest e2e/observability-center/query-service/ -q
```

Minimal validation (must pass before delivery): `node e2e/observability-center/frontend/run-all.mjs` (frontend) and `pytest --collect-only -q` (query-service, must be discoverable).

## Known limitations

1. Query-service tests are automatically skipped when `OBS_QUERY_SERVICE_URL` is not set or the service is unreachable.
2. Frontend tests import source modules from `observability-center/src/` via a relative path; the `observability-center` repository must be available at a known location.
3. The `i18n.test.mjs` test requires mocking `document.documentElement.lang` and `window` objects; Node's lack of a real DOM is handled via inline mocks.
