# Workflow Engine SDK Test Report

> Version: 26-winter (deployed workflow-exec-engine) | Date: 2026-11-30 | Prepared by: OpenAN-QA-Lead | Review status: Pending review
> Related test plan: [docs/plans/26-winter/workflow-engine-sdk-test-plan.md](../plans/26-winter/workflow-engine-sdk-test-plan.md) | Version milestone: `26-winter`
> Archive path: `docs/reports/26-winter/`

---

## 1. Test Overview

### 1.1 Test Objects and Versions

| Component | Repository | Version under test | Notes |
|------|------|---------------------------|------|
| Workflow Engine SDK | `workflow-engine-sdk-python` | 26-winter (deployed `workflow-exec-engine`) | DAG execution / result callback / state sync / task dispatch |
| Mockagent gateway | `openan-demo/mockagent` | 26-winter | remote-task agent fixture (port 9300) |
| Orchestration Center / Registry Center | — | v1.0.2 (deployed image) | used for card resolution in remote-task cases |

### 1.2 Test Scope

Executed the full `FIT-workflow-engine-sdk-*` case set (28 cases) from the workflow-engine-sdk test plan:
DAG execution (8), result callback (5), state sync (8), task dispatch (7). Remote-task cases run against the mockagent gateway; deterministic cases use stub engine clients and self-loop steps (no network). 26/28 executed; 2 cases reported NOT RUN due to missing environment infrastructure (see §2.4).

### 1.3 Test Environment

| Item | Value |
|----|------|
| Deployment mode | Online Helm (KIND cluster, release `openan` v0.1.0, namespace `openan`) |
| Access path | `kubectl port-forward` → registry `127.0.0.1:15000`, OC `127.0.0.1:15001`; mockagent gateway `127.0.0.1:9300` |
| Test framework | pytest + pytest-asyncio (`.venv-sdk`), httpx |
| LLM dependency | None (stub / self-loop / synthetic cards) |
| Execution period | 2026-11-30 |

### 1.4 Execution Period and Personnel

| Item | Content |
|----|------|
| Execution period | 2026-11-30 |
| Executor | OpenAN-QA-Lead (agent) |
| Test owner | Leo Yang |

---

## 2. Case Execution Results

### 2.1 Overall Data

| Metric | Value | Target | Met |
|------|------|------|------|
| Number of planned cases | 28 | — | — |
| Case execution rate | 26/28 = 92.9% (2 NOT RUN, env gap) | =100% | ⚠️ |
| Case pass rate (executed) | 26/26 = 100% | FIT ≥95% | ✅ |
| P0 pass rate | 7/7 = 100% | =100% | ✅ |
| P1 pass rate | 14/15 = 93.3% (1 NOT RUN) | =100% | ⚠️ |
| P2 pass rate | 5/6 = 83.3% (1 NOT RUN) | ≥80% | ✅ |

### 2.2 Layered Results

| Layer | Executed | Passed | Skipped (NOT RUN) | Pass rate (executed) |
|------|--------|------|--------|------|
| FIT | 26 | 26 | 2 | 100% |

### 2.3 Automation and Execution Layer Statistics

| Metric | Value |
|------|------|
| Automation rate | 28/28 = 100% (`e2e/workflow-engine-sdk/`, pytest) |
| Smoke / full | smoke: 3 (result-callback-001, task-dispatch-001/002); full: 25 |
| NOT RUN cases | 2 (state-sync-004, state-sync-007) |

### 2.4 Failed / Skipped Case List

| Case | Priority | Result | Reason |
|------|--------|------|------|
| state-sync-007 (Resume an interrupted execution event stream without duplicates) | P1 | NOT RUN | Requires execution-observation ingest/replay endpoints not provisioned in this environment |
| state-sync-004 (Surface SDK events to the center as task updates) | P2 | NOT RUN | Requires host-agent-runtime task-update forwarding not provisioned |

No failed cases among those executed.

---

## 3. Defect Statistics

### 3.1 Defect Overview

| Severity | New | Closed | Remaining |
|--------|------|--------|------|
| P0 | 0 | 0 | 0 |
| P1 | 0 | 0 | 0 |
| P2 | 0 | 0 | 0 |

### 3.2 Remaining Defects and Risks

None. The SDK behavior exercised by the executed cases (validation error joining, route-decision emission, artifact/message output projection, on_finish final-result handoff, state persistence, task dispatch and cancellation) all matched the plan. No P0/P1 defect was found.

---

## 5. Coverage and Requirement Traceability

| Metric | Value | Target | Met |
|------|------|------|---------|
| Requirement coverage (26/28 cases executed) | 92.9% | 100% | ⚠️ (2 env-gap) |

The two NOT RUN cases depend on orchestration-center observation/host-runtime infrastructure that is out of scope for this environment; they are marked to run once those endpoints are provisioned.

---

## 7. Conclusions and Recommendations

- [ ] Meets FIT exit criteria (blocked only by 2 env-gap NOT RUN cases)

**Conclusions and recommendations**: The workflow-engine-sdk passes 26/26 executed FIT cases with no defects. Verified behaviors include DAG validation/route decisions, upstream result projection (artifact and message-only), final-result handoff to on_finish, execution-state persistence, and task dispatch/cancellation. Two cases are NOT RUN pending observation/host-runtime infrastructure. Recommend Go once the two NOT RUN cases are exercised in an environment with the observation endpoints, or with explicit risk acceptance of their gap.

---

## 8. Review Record

| Item | Content |
|----|------|
| Review date | pending |
| Attendees | Integration Testing WG |
| Sign-off | |
| Review comments | |
