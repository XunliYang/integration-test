# OpenAN Demo Test Report (RC0)

> Version: v0.1 | Date: 2026-12-07 | Prepared by: 20030512 | Review status: Pending review
> Related case table: [testcases-openan-demo.csv](../../plans/26-winter/testcases-openan-demo.csv) | Version milestone: `26-winter`
> Archive path: `docs/reports/26-winter/rc0/` (merged via PR after passing Integration Testing WG review)
> Baseline: the 2026-12-04 run of the same suite (3 passed / 2 skipped / 0 failed); this RC0 run re-validates it on current `main` (`820966f`, product `main` @ `96bfbce`) and re-reproduces the open gateway defect (`openan-demo#67`).

---

## 1. Test Overview

### 1.1 Test Objects and Versions

| Component | Repository | Version under test | Notes |
|------|------|---------------------------|------|
| mockagent engine (gateway, agents, datasets) | `project-openan/openan-demo` | `main` @ `96bfbce` (clean checkout; the suite materializes a throwaway copy under the pytest tmp dir and rewrites all ports) | The product checkout is never modified; every case leaves zero residue |
| Management console + stub registry | same checkout (scenario-showcase components) | same | Spawned per case by the self-contained harness in `e2e/openan-demo/_support/` |
| Workflow engine (SDK) | `project-openan/workflow-engine-sdk-python` | `workflow-exec-engine` 0.1.2 (OC repository venv) | Test interpreter: the orchestration-center repository venv (fastapi/uvicorn/sqlalchemy/pyjwt/httpx/a2a-sdk/a2a-t-sdk present; no new dependency is added by the suite) |

### 1.2 Test Scope

Executed per the 26-winter case table: 5 rows (1 P0, 2 P1, 2 P2). Deviations from the plan:

| Deviation | Reason | Impact |
|------|------|------|
| `scenario-lifecycle-001` (P0) and `scenario-lifecycle-002` (P1) skip | The two cases are env-gated by design: they need an external demo management deployment (`E2E_DEMO_MANAGEMENT_URL` + `E2E_DEMO_DISPOSABLE=1` + scenario/credentials/seed-cards/runtime contract) | The only P0/P1 gap of this domain; see 2.4 and 7 for the exact unblock contract |
| `scenario-lifecycle-003` (P1) executed in its merged form; a strengthened host-level assertion exists only as a local carrier and is NOT part of this run's green result | The strengthened assertion fails on the open product defect `openan-demo#67`; committing it before the fix would break `main` | The merged form passes; the defect is reported through the issue + this report (3.2), not through a failing case on `main` |

### 1.3 Test Environment

| Item | Value |
|----|------|
| Deployment mode | Fully self-contained: each case materializes a throwaway copy of `<openan-demo>/mockagent`, allocates dynamic ports, spawns console + gateway + stub registry + engine agents as child processes of the test interpreter, and deletes everything with the pytest tmp dir |
| Product checkout state | `main` @ `96bfbce`, never touched (ports, workDir and data directories are rewritten inside the throwaway copy) |
| External dependencies | None (no real registry, no LLM, no network) |
| Engine interpreter | Provisioned by the harness into the pytest tmp dir (reuses the OC venv) |

### 1.4 Execution Period and Personnel

| Item | Content |
|----|------|
| Execution period | 2026-12-07 (baseline 2026-12-04) |
| Executor / test owner | 20030512 |

---

## 2. Case Execution Results

### 2.1 Overall Data

| Metric | Value | Target | Met |
|------|------|------|---------|
| Planned cases | 5 (P0 1, P1 2, P2 2); automated: 5 (100%) | — | — |
| Case execution rate | 60% (3 of 5 executed; 2 skipped with a recorded reason) | =100% | **No — the P0 row is among the skips; see 2.4** |
| Case pass rate (executed) | 100% (3/3) | FIT ≥95% | Yes |
| **P0 pass rate** | **0/1 executed** (lifecycle-001 environment-gated) | =100% | **No — environment prerequisite, see 7** |
| **P1 pass rate** | 1/2 executed (lifecycle-002 environment-gated; lifecycle-003 green) | =100% | **No — environment prerequisite, see 7** |
| P2 pass rate | 100% (2/2) | ≥80% | Yes |
| Failed cases | 0 (a separate defect-reproduction run of lifecycle-003's strengthened carrier fails by design; see 3.2) | 0 | Yes |
| Node-level result | 5 collected, **3 passed / 2 skipped / 0 failed**, exit code 0, 361.7 s (0:06:01) | — | — |

### 2.2 Layered Results

| Layer | Executed | Passed | Pass rate | Notes |
|------|--------|------|--------|------|
| FIT | 3 of 5 rows | 3 | 100% of executed | scenario-lifecycle-003 (gateway single-port Task-T), scenario-lifecycle-004 (orphan reap after console restart), registry-integration-001 (heartbeat publication) |
| SIT | 0 | 0 | — | No SIT rows in this component's table |
| Deployment modes | Self-contained harness | 3/3 | 100% | The env-gated deployment cases (lifecycle-001/002) target an externally managed deployment |

### 2.3 Automation and Execution Layer Statistics

| Metric | Value |
|------|------|
| Automation rate | 100% (5/5 rows) |
| Self-containment | 3/3 executed rows need no external deployment, no registry, no LLM |
| Cases marked `skip-temporarily` | 0 (both skips are environment gates with the reason recorded in the run log) |

### 2.4 Failed / Skipped List

None failed. Skips (2 of 5 nodes), both with recorded reasons:

| Case | Priority | Reason | Unblock contract |
|------|------|------|------|
| `scenario-lifecycle-001` — run and stop one mockagent scenario | **P0** | `configured deployment requires E2E_DEMO_MANAGEMENT_URL` — needs a disposable, externally managed demo management deployment | Provide: `E2E_DEMO_MANAGEMENT_URL` (base URL), `E2E_DEMO_DISPOSABLE=1`, `E2E_DEMO_SCENARIO_ID`, `E2E_DEMO_USERNAME`/`PASSWORD` (admin), `E2E_DEMO_ORGANIZATION`, `E2E_DEMO_RUNTIME_ROOT` + two fresh `E2E_DEMO_RUNTIME_FILES`, `E2E_DEMO_SEED_CARDS` (one AgentCard for the scenario's workflow host), `E2E_DEMO_TASK_TEXT`, `E2E_DEMO_TASK_TEMPLATE_URI` (`Task-T/…`), `E2E_DEMO_EXPECTED_RESULT`; the deployment must publish fixture cards into the shared registry (`REGISTRY_CENTER_URL`) |
| `scenario-lifecycle-002` — unknown scenarios cannot change registered state | **P1** | Same gate (`E2E_DEMO_MANAGEMENT_URL` + disposable catalog) | Same deployment as above (shares the session) |

---

## 3. Defect Statistics

### 3.1 Defect Overview

| Severity | New | Closed | Remaining | SLA compliance (Framework §9.1) |
|--------|------|--------|------|--------------------------|
| P0 | 0 | 0 | 0 | — |
| P1 | 0 | 0 | **1 (open: `openan-demo#67`, re-reproduced today)** | 3 business days (no maintainer response yet) |
| P2 | 0 | 1 (fixed by PR #65: `#66`, verified earlier) | 0 | — |
| P3 | 0 | 0 | 0 | — |

No new defect this round; the one open defect is a carry-over with fresh reproduction evidence.

### 3.2 Remaining Defects and Risks

| Item | Severity | Impact | Workaround | Risk acceptor | Latest fix version |
|-------|--------|------|---------|-----------|-------------|
| **`openan-demo#67` — workflow-mode dispatch cards lack a reachable `publicUrl`**: `mockagent_engine/gateway.py` builds the scenario define without `publicUrl`, so a workflow-mode host resolves standalone dead ports; every host connection fails and the engine silently falls back to the dataset stub. Re-reproduced 2026-12-07 (119.1 s): the strengthened host-level assertion of lifecycle-003 fails with `assert 'workflow-execution-report' in ['stub.ran-energy-saving']` — the Task-T metadata carries only the dataset-stub marker, no host execution report. | P1 (host dispatch unusable through the gateway) | The gateway serves scenario tasks from stub data instead of executing the real workflow; the host-execution path of the demo cannot be accepted until fixed | The merged (assertion-light) form of lifecycle-003 stays green on `main`; the strengthened assertion is held back as a local carrier until the fix lands, then delivered as a follow-up PR | Feature WG (openan-demo) | Pending — no response on the issue since 2026-12-04 |
| `registry-center#105` (open) affects the heartbeat path's real-registry variant | P2, cross-component | registry-integration-001 runs against the harness stub registry and is unaffected; the real-registry heartbeat quality depends on the pending registry fix | Tracked in the registry report thread | Feature WG (registry) | Pending |
| Lifecycle-001/002 environment gap (2.4) | Environment prerequisite, not a defect | The domain's only P0 row is unexecuted | Stand up the demo management deployment (2.4 contract) or extend the self-contained harness to serve it (see 7) | Integration Testing WG | — |

### 3.3 Defect Trend

2 defects filed this milestone on this component: `#66` (closed, PR #65, follow-up case green) and `#67` (open, 3 days without maintainer response, reproduction refreshed today). The executed suite itself has produced identical verdicts (3 passed / 2 skipped) on 2026-12-04 and 2026-12-07.

---

## 4. Non-Functional Test Results

### 4.1 Performance

Single-run observation (n = 1, 2026-12-07):

| Case | This run | Conclusion |
|------|------|------|
| scenario-lifecycle-003 (gateway Task-T on one port) | included in the 6:01 session | Green; per-case wall clock is dominated by engine spawn (~30 s per case) |
| scenario-lifecycle-004 (orphan reap) | included | Green; includes a console restart |
| registry-integration-001 (heartbeats) | included | Green; heartbeat cadence asserted against the stub registry |
| Whole suite | 361.7 s for 3 executed cases | Self-contained spawn cost dominates; acceptable |
| Defect reproduction (lifecycle-003 strengthened carrier, not on `main`) | 119.1 s, fails at the host-report assertion | Evidence for `openan-demo#67` |

### 4.2–4.4 Stress / 7×24h stability / Fault injection

Not executed this round (no capacity or long-run requirements in this component's CSV; fault behavior is covered by lifecycle-004's console-restart orphan reap and lifecycle-002's unknown-scenario rejection).

### 4.5 Security

Authentication (console login, JWT) is exercised incidentally by the harness; no security-specific rows exist in this component's table.

---

## 5. Coverage and Requirement Traceability

| Metric | Value | Target | Met |
|------|------|------|---------|
| Case rows with an automated counterpart | 5/5 (100%) | 100% | Yes |
| Case rows executed and green | 3/5 (P0 0/1, P1 1/2, P2 2/2) | P0/P1 = 100% | **No — the 2 unexecuted rows are environment-gated (2.4), not product failures** |

---

## 6. Quality Metrics Summary (Release Decision Input)

| Metric | Value | Notes |
|--------|------|------|
| Case execution rate | 60% (3/5) | Both gaps are the same deployment prerequisite |
| Pass rate (executed) | 100% (3/3), 0 failures | Identical verdicts on 12-04 and 12-07 |
| Remaining defects | P1 1 (`openan-demo#67`), P2 0 | Reproduction refreshed in this round |
| Automation rate | 100% (5/5) | The 2 gated rows have their automation ready; only the target deployment is missing |
| Flaky rate | 0% | Two consecutive full runs, identical verdicts |
| Zero-residue check | Pass | Throwaway copies live and die with the pytest tmp dir; the product checkout is untouched (status identical before/after the run) |

---

## 7. Conclusions and Recommendations

- [ ] Meets FIT exit criteria — **blocked by the environment prerequisite, not by product quality**: P0 0/1, P1 1/2 executed
- [x] Executed set is 100% green with 0 failures, and the open defect has a fresh, filed reproduction
- [x] RC0 problem report delivered: the two blocking items below are the complete path to P0/P1 = 100%

**Path to P0/P1 = 100% at the final regression:**

1. **Stand up the demo management deployment for lifecycle-001/002.** Two options, in order of preference:
   - *Harness extension (recommended):* extend `e2e/openan-demo/_support/` (our own support code; no product change) with a session-scoped deployment provider that reuses the components the harness already runs (console + gateway + engine) and publishes the seed cards into the shared registry, then fills the `E2E_DEMO_*` contract from 2.4. This makes both rows self-contained like the other three.
   - *Shared deployment:* the openan-demo team provides the disposable management deployment the `E2E_DEMO_*` contract describes (it must be disposable per run: fresh scenario runtime paths, fixture cards, admin credentials).
2. **Fix `openan-demo#67`** (gateway `publicUrl` for workflow-mode dispatch cards). After the fix, the strengthened host-level assertion of lifecycle-003 — held locally as the reproduction carrier — is delivered as a follow-up PR, upgrading the case from "gateway serves a task" to "gateway serves a *host-executed* task".

---

## 8. Review Record

| Item | Content |
|----|------|
| Review date | Pending |
| Attendees | Integration Testing WG / Feature WG (openan-demo) |
| Sign-off | Pending |
| Review comments | Pending |

---

## Appendix

- Evidence (local run artifacts): console capture of the full suite (3 passed / 2 skipped / exit 0, 361.7 s) and of the separate defect-reproduction run of the strengthened lifecycle-003 carrier (1 failed in 119.1 s, `assert 'workflow-execution-report' in ['stub.ran-energy-saving']`).
- Reproduction (top-level of the `integration-test` checkout): `& <oc-venv-python> -m pytest e2e\openan-demo -q` (self-contained; needs the sibling `openan-demo` checkout or `OPENAN_DEMO_REPO`).
- Case table: [testcases-openan-demo.csv](../../plans/26-winter/testcases-openan-demo.csv) · Harness: `e2e/openan-demo/_support/harness.py` · Environment contract for the gated rows: `e2e/framework/live.py` (`E2E_DEMO_*` in `e2e/.env.template`)
- Related issues: `openan-demo#67` (open, P1, reproduction refreshed), `openan-demo#66` (closed, verified), `registry-center#105` (open, cross-component)
