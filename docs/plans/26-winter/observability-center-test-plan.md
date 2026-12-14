# Observability Center Test Plan

> Version: v1.0 | Date: 2026-12-08 | Author: Integration Testing WG | Review status: Pending review
> Related feature proposal: https://github.com/project-openan/observability-center | Version milestone: `26-winter`
> Archive path: `docs/plans/26-winter/` (merged via PR after review approval)

---

## 1. Overview

### 1.1 Purpose

Verify that the `observability-center` frontend plugin and query-service integrate correctly
with the OpenAN observability data pipeline. The suite covers config resolution, HTTP client,
OTLP adapter, token usage attributes, metric mapping, i18n, Prometheus query data layer,
formatting utilities, network error translation, span tree building, URL resolution, and the
query-service HTTP API endpoints.

### 1.2 Scope

**In scope** (aligned with the integration testing boundaries in Framework §5.2):

- Frontend plugin module integration: config → client → adapter → metric-map data flow
- Query-service HTTP API: healthz, workflow list, workflow detail, trace, logs, metrics
- Prometheus query data layer: 15 metric-family fetch functions
- Utility libraries: format, net-error, span, urls, token-attrs, i18n

**Out of scope**:

- React component rendering (UI layout and styling — requires Playwright/browser automation)
- Query-service internal Python unit tests (repository.py, service.py, server.py — covered
  indirectly via HTTP API integration tests)
- complaint-observability-demo Java integration (separate module)
- Performance benchmarks (specialized performance testing)

### 1.3 References

| Document | Link/Path |
|------|----------|
| OpenAN Integration Testing Process and Framework | `docs/OpenAN Integration Testing Process and Framework.md` |
| Feature proposal | https://github.com/project-openan/observability-center |
| Component API documentation | `observability-center/observability-query-service/openapi.yaml` |
| Deployment contract | `observability-center/README.md` |
| Compatibility matrix | N/A (frontend plugin + Python service, no K8s dependency) |

---

## 2. Objects Under Test

| Component | Repository | Version/Build | Test Layer | Notes |
|------|------|----------|----------|------|
| Observability Center Frontend Plugin | `observability-center` | 1.22.3 | FIT | Config, client, adapter, metric-map, i18n, prom-query, format, net-error, span, urls, token-attrs |
| Observability Query Service | `observability-center/observability-query-service` | 0.1.0 | FIT | HTTP API: healthz, workflows, trace, logs, metrics |

---

## 3. Test Strategy

### 3.1 Test Layers

| Layer | Executor | Scope |
|------|--------|------|
| FIT | Feature WG | Integration correctness of frontend plugin modules and query-service API |

### 3.2 Test Types

Aligned with Framework §10; check as needed for the feature:

- [x] Functional testing (API integration, data flow, config resolution)
- [x] Exception testing (non-2xx responses, missing metrics, invalid inputs)
- [ ] A2A-T protocol testing (N/A — not applicable to observability-center)
- [ ] Performance testing (N/A — specialized test plan)
- [ ] Stress/capacity testing (N/A)
- [ ] Long-duration stability testing (N/A)
- [ ] Reliability/fault injection (N/A for module-level FIT)
- [ ] Security testing (N/A for module-level FIT)
- [ ] Compatibility testing (N/A — frontend + Python, no K8s)
- [ ] Deployment mode testing (N/A)

### 3.3 Test Method

- Frontend tests: run with `node` (no framework dependency); mock `window`, `globalThis`,
  `document`, `fetch` inline; react is stubbed for i18n module import resolution
- Query-service tests: run with `pytest` against a running `observability-query-service`
  instance at `OBS_QUERY_SERVICE_URL`; auto-skip when service is unavailable
- Prohibitions: no sleep-based synchronization; no shared mutable state between cases;
  no missing assertions (log-only); teardown not applicable (read-only API)

### 3.4 Automation Strategy

- 100% of P0/P1 cases automated and repeatable
- `execution` label layering: `smoke` (PR gate) / `full` (daily) — Python tests carry
  pytest markers; JS tests use the `check()` pattern with case ID in the test name
- Query-service tests auto-skip when `OBS_QUERY_SERVICE_URL` is not set

---

## 4. Test Scenarios

| Scenario ID | Scenario Description | Components | Priority | Notes |
|---------|---------|----------|--------|------|
| SCN-observability-center-001 | Config resolution: runtime file, global, query param, legacy DATA_URL | observability-center | P0 | Config priority chain |
| SCN-observability-center-002 | HTTP client: createObsClient, request, ApiError, anyValue | observability-center | P0 | Client API contract |
| SCN-observability-center-003 | OTLP adapter: buildTask, buildListTask, buildCharts | observability-center | P0 | Data mapping |
| SCN-observability-center-004 | Token usage: hasTokenUsage, getTokenTotal, isTokenCardKey | observability-center | P1 | Token attributes |
| SCN-observability-center-005 | Metric mapping: resolveMetricCharts, metricAvailability | observability-center | P1 | Metric resolution |
| SCN-observability-center-006 | i18n: t(), hasText(), locale detection and fallback | observability-center | P1 | Internationalization |
| SCN-observability-center-007 | Prom-query: 15 metric-family fetch functions | observability-center | P1 | Prometheus data layer |
| SCN-observability-center-008 | Format utilities: pad2, fmtTime, fmtMs, fmtValue, agentStats | observability-center | P1 | Formatting |
| SCN-observability-center-009 | Net-error: explainNetworkError, summarizeNetworkError | observability-center | P1 | Error translation |
| SCN-observability-center-010 | Span tree: buildSpanTree parent-child, sorting, orphans | observability-center | P1 | Span hierarchy |
| SCN-observability-center-011 | URLs: resolveLangfuse/Grafana/Prometheus/DataUrl | observability-center | P1 | URL resolution |
| SCN-observability-center-012 | Query-service API: healthz, workflows, detail, trace, logs, metrics | observability-center | P0 | HTTP API integration |

---

## 5. Test Case Design

### 5.1 Numbering Rules

- FIT cases: `FIT-observability-center-<topic>-<number>`, e.g. `FIT-observability-center-config-001`

### 5.2 Priority Definitions

| Priority | Definition | Pass Rate Requirement |
|--------|------|-----------|
| P0 | Scenarios that block the core path | 100% (TRR entry and release gate) |
| P1 | Major functionality impaired but with workarounds | 100% |
| P2 | General scenarios | ≥80% |

### 5.3 Label Dimensions

Every case must carry the full set of labels in code: `feature`, `environment`, `components`,
`priority`, `execution` (`smoke`/`full`/`slow`), `skip` (temporary skips must reference an issue).

Python tests implement labels via pytest markers; JS tests embed case IDs and priorities in
test names and use the `check()` pattern for deterministic execution.

### 5.4 Case Table

Cases are carried in a 16-column CSV archived in the same directory as this plan:
`docs/plans/26-winter/testcases-observability-center.csv`. P0/P1 cases have the requirement
link filled in. See [Test Case Table Field Description](testcases-template-fields.md) for
field filling rules.

### 5.5 Case Design Requirements

- Every case includes: preconditions, steps, assertions, and cleanup actions
- Cases must be independently repeatable; no execution order dependency
- Session-level fixtures are limited to read-only configuration

---

## 6. Test Environment and Data

### 6.1 Environment Topology

| Item | Value |
|----|------|
| Deployment mode | Offline (local Node.js + optional Python service) |
| Node.js version | 18+ |
| Python version | 3.9+ (query-service tests only) |
| Query-service | Running at `OBS_QUERY_SERVICE_URL` (optional — tests skip if not set) |
| OTel Collector | Not running (tests use mock fetch / in-memory data) |
| Storage stack | Not running (optional — not required for FIT) |

### 6.2 Dependent Services

| Dependency | Configuration | Notes |
|------|---------|------|
| observability-query-service | `OBS_QUERY_SERVICE_URL` env var | Required for query-service tests; skip if not set |
| React | Stubbed in Node (no full React install needed) | i18n/index.js imports React; run-all.mjs auto-stubs |

### 6.3 Test Data

- Frontend tests: inline mock data (window globals, mock fetch responses, mock OTLP signals)
- Query-service tests: requires at least one ingested workflow for detail/trace/logs/metrics tests

### 6.4 Environment Variables

See `e2e/.env.template` at the repository root; newly introduced variables must be synchronized
to the template and documented in the README.

| Variable | Purpose | Default |
|----------|---------|---------|
| `OBS_QUERY_SERVICE_URL` | Query-service base URL | `http://127.0.0.1:8080` |
| `OBS_CENTER_SRC` | Path to observability-center/src (for JS test imports) | `../../../../observability-center/src` |

---

## 7. Entry and Exit Criteria

| Gate | Criteria | Source |
|------|------|------|
| TRR entry (into FIT) | P0/P1 pass rate = 100%, P2 ≥ 80% | Framework §8.1 |
| FIT exit | Overall pass rate ≥ 95%, failed cases archived as issue + `skip-temporarily` | Framework §8.2 |

---

## 8. Defect Management

- Severity classification and SLA per Framework §9.1
- Failed cases automatically archived as issues with test output attached
- Fix PRs must add regression cases and rerun all FIT cases for the feature

---

## 9. Schedule and Responsibilities

| Milestone | Date | Owner | Deliverable |
|------|------|--------|--------|
| Test plan review approved | 2026-12-08 | eureka-sss | This plan merged into `docs/plans/26-winter/` |
| Case writing completed | 2026-12-08 | eureka-sss | Case CSV + automation code |
| FIT completed / report review | 2026-12-08 | eureka-sss | Test report `docs/reports/26-winter/` |

## 10. Risks and Mitigations

| Risk | Impact | Mitigation |
|------|------|---------|
| Query-service not running | Query-service tests skip | Auto-skip via conftest.py; frontend tests run independently |
| React import fails in Node | i18n tests fail | run-all.mjs auto-stubs react in source tree's node_modules |
| prom-query.js snapshot cache shared across tests | Test interference | Each test uses a unique runId to avoid cache hits |

---

## 11. Deliverables and Archive

| Deliverable | Archive Path |
|--------|--------|
| Test plan (this document) | `docs/plans/26-winter/` |
| Case table CSV | `docs/plans/26-winter/testcases-observability-center.csv` |
| Test code | `e2e/observability-center/` |
| Test report | `docs/reports/26-winter/observability-center-test-report.md` |

---

## Appendix

- Test Checklist: `../../docs/openan-test-checklist.md`
- Framework document: `../../docs/OpenAN Integration Testing Process and Framework.md`
