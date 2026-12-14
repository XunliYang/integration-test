# Orchestration Center Test Report (RC0)

> Version: v0.1 | Date: 2026-12-07 | Prepared by: 20030512 | Review status: Pending review
> Related case table: [testcases-orchestration-center.csv](../../plans/26-winter/testcases-orchestration-center.csv) | Version milestone: `26-winter`
> Archive path: `docs/reports/26-winter/rc0/` (merged via PR after passing Integration Testing WG review)
> Baseline: the 2026-12-04 full-suite run (59 passed / 30 skipped / 0 failed) on the same deployment recipe; this RC0 run re-validates it on current `main` (`820966f`) and adds the SQL-storage legs that the baseline environment could not execute.

---

## 1. Test Overview

### 1.1 Test Objects and Versions

| Component | Repository | Version under test | Notes |
|------|------|---------------------------|------|
| Orchestration Center backend | `project-openan/orchestration-center` | `main` @ `d634147` (clean checkout; local-only `etc/conf/server.conf` / `server.properties` edits reverted after the run) | Single-instance backend, port 5001 (file mode) and port 5002 (disposable PostgreSQL-mode instance for api-channel-005) |
| Agent Registry | `project-openan/registry-center` | `main` @ `9a2722a` (served from a `git archive` snapshot, so the product checkout is never touched) | Shared registry on port 5000; HTTPS / client-cert / card signing / owner isolation disabled via snapshot-local `server.conf` shaping for the test deployment |
| Workflow engine (SDK) | `project-openan/workflow-engine-sdk-python` | `workflow-exec-engine` 0.1.2 (installed in the OC venv from the SDK checkout `01b9b31`) | Powers host-side execution, observation reporting and dispatch proofs |
| PostgreSQL | dependency | PostgreSQL 16.14, user-space instance on 127.0.0.1:5433 | Backs the SQL-storage legs and the api-channel-005 disposable center; databases are created and dropped per case |
| MySQL | dependency | **Not present on the execution host** | The 14 MySQL storage legs stay environment-gated (see 1.2 and 2.4) |
| Model endpoints | test-owned stub | `e2e/orchestration-center/drivers/model_stub.py` on port 18993 | Deterministic LLM stub wired through `fixtures/models-stub.yaml`; no real LLM is called |

### 1.2 Test Scope

Executed per the 26-winter case table: all 47 rows (5 P0, 34 P1, 8 P2), each mapped to one automated case in `e2e/orchestration-center/`. Deviations from the plan:

| Deviation | Reason | Impact |
|------|------|------|
| Executed as two pytest invocations: the full suite (reference + PostgreSQL profile), then api-channel-005 alone against a disposable SQL-mode center | api-channel-005 requires a center with SQL persistence and account self-registration; the reference center is file-mode by design | Row-level coverage is unaffected: every row has one executed, green invocation; node-level numbers are reported per invocation |
| 14 MySQL storage legs skipped | No MySQL server is available on the execution host (PostgreSQL 16 is) | Variant-level gap only: every affected row already has its file leg and its PostgreSQL leg green; see 2.4 and 7 |
| `test_scoped_ingest_dedup_and_psop_isolation` skipped (not mapped to any CSV row) | Needs preset observation credentials (`E2E_OBSERVATION_A/B_*`) not provisioned in this round | No case-row impact; listed for completeness |
| SQL-storage legs first executed in this round (0 → 14 executed vs. the 12-04 baseline) | Local PostgreSQL 16 instance + the `E2E_SQL_POSTGRESQL_*` contract now provisioned on the execution host | The two P1 cluster rows (storage-deployment-002/003), previously fully gated, are now executed and green on PostgreSQL |

### 1.3 Test Environment

| Item | Value |
|----|------|
| Deployment mode | Single-host loopback: registry (5000) + center (5001, file mode) + disposable SQL-mode center (5002) + model stub (18993) + role-pilot instances (18991/18992, started by the suite) |
| Cluster size | Single execution host; cluster cases start their own two-replica centers against shared SQL storage |
| LLM dependency | Deterministic test-owned stub (`LLM_CONFIG_FILE=fixtures/models-stub.yaml` + `LLM_CHAT_API_KEY` injected through the environment) |
| External database | PostgreSQL 16.14 (user-space, trust auth, disposable `fit_oc_*` databases); no MySQL |
| Persistence modes exercised | `file` (default reference), `postgresql` (14 legs + the api-channel-005 center); `mysql` gated |
| Credentials | All secrets generated per session into an untracked `e2e/.env` (deleted after the run); nothing is committed; the center admin uses the OC `v4` password scheme |
| Center-side shaping (local-only, reverted after the run) | `role_registry_path` / `role_execution_mode=pilot` / `deployment_environment=testing` / `role_catalog_path` / `role_execution_scope` / `role_authorized_instances` in `etc/conf/server.conf`; `flowcontrol.ratelimit.login=300` in `etc/conf/server.properties`; `auth.register.enabled=true` for the disposable SQL-mode center only |

### 1.4 Execution Period and Personnel

| Item | Content |
|----|------|
| Execution period | 2026-12-07 (full revalidation; baseline 2026-12-04) |
| Executor / test owner | 20030512 |

---

## 2. Case Execution Results

### 2.1 Overall Data

| Metric | Value | Target | Met |
|------|------|------|---------|
| Planned cases | 47 (P0 5, P1 34, P2 8); automated: 47 (100%) | — | — |
| Case execution rate (rows with at least one executed leg) | 100% (47/47, across the two invocations) | =100% | Yes |
| Case pass rate (overall) | 100% of executed rows (47/47) | FIT ≥95% | Yes |
| **P0 pass rate** | **100% (5/5)** | =100% | **Yes** |
| **P1 pass rate** | **100% (34/34; 33 in the full-suite run + api-channel-005 in the SQL-center run)** | =100% | **Yes** |
| P2 pass rate | 100% (8/8) | ≥80% | Yes |
| Failed cases | 0 | 0 | Yes |
| Node-level result (full-suite invocation) | 89 collected, **73 passed / 16 skipped / 0 failed / 0 errors**, exit code 0, 552.7 s | — | — |
| Node-level result (SQL-center invocation) | 1 collected, **1 passed / 0 skipped / 0 failed**, exit code 0, 6.7 s | — | — |

### 2.2 Layered Results

| Layer | Executed | Passed | Pass rate | Notes |
|------|--------|------|--------|------|
| FIT | 47 rows (89 + 1 nodes) | 47 rows | 100% | Sandbox verification (15), execution observation (4), PSOP revision, dispatch proof (2), BPMN export, solution package, role catalog, workflow query (2), workflow generation (2), workflow template, role execution, storage backends (2), storage deployment (3), feature configuration (6), API channel (5) |
| SIT | 0 | 0 | — | This component's CSV has no SIT rows; cross-component SIT lives in the `e2e/system-integration` domain |
| A2A-T protocol conformance | Indirect | — | — | Task-T dispatch, host reporting and signed dispatch are exercised through the product API; dedicated conformance cases belong to the SDK / a2a-t domains |
| Deployment modes (storage backends) | `file` + `postgresql` | all green | 100% of executed | `mysql` legs environment-gated (14 legs, no MySQL server on the host) |

### 2.3 Automation and Execution Layer Statistics

| Metric | Value |
|------|------|
| Automation rate | 100% (47/47 rows); P0 100% (5/5), P1 100% (34/34), P2 100% (8/8) |
| SQL-storage legs executed | 28 planned variants → 14 executed and green (PostgreSQL 16.14); 14 skipped (MySQL, environment-gated) |
| Cases marked `skip-temporarily` | 0 (no row is skipped; only variant legs and one non-mapped node are, each with the reason recorded) |

### 2.4 Failed / Skipped List (node level)

No failures in either invocation. Skips in the full-suite invocation (16 of 89 nodes), all with recorded reasons:

| Skipped node | Reason | Disposition |
|------|------|------|
| `test_api_channel_contracts.py::test_card_management_uses_admin_session_and_preserves_registry_key` (row api-channel-005, P1) | Requires a disposable SQL center with normal account self-registration | **Executed and passed in the second invocation** against a PostgreSQL-mode center with `auth.register.enabled=true` (6.7 s) |
| `test_api_channel_contracts.py::test_scoped_ingest_dedup_and_psop_isolation` | Requires preset observation credentials (`E2E_OBSERVATION_A/B_*`) | Not mapped to any CSV row; left gated this round |
| 14 MySQL storage legs: cluster-replay ×2, retrieval-profiles ×3, role-profiles ×1, storage-profiles ×4, tls-reporting ×3, workflow-generation-profiles ×1 | `configured deployment requires E2E_SQL_MYSQL_HOST` — no MySQL server on the execution host | Variant-level gap: every affected row is green on its file and PostgreSQL legs |

---

## 3. Defect Statistics

### 3.1 Defect Overview

| Severity | New | Closed | Remaining | SLA compliance (Framework §9.1) |
|--------|------|--------|------|--------------------------|
| P0 | 0 | 0 | 0 | — |
| P1 | 0 | 0 | 0 | — |
| P2 | 0 | 1 (verified closed) | 0 | — |
| P3 | 0 | 0 | 0 | — |

No new product defect was found in this round. One previously filed defect is verified closed on current `main`: `orchestration-center#232` (legacy PSOP auth gating), fixed by PR #237 and covered by the green `sandbox-verify-015` case.

### 3.2 Remaining Defects and Risks

| Item | Severity | Impact | Workaround | Risk acceptor | Latest fix version |
|-------|--------|------|---------|-----------|-------------|
| MySQL storage legs cannot execute on this host (no MySQL server) | Environment prerequisite, not a defect | 14 variant legs across 10 rows stay unexecuted; row-level P0/P1/P2 results are unaffected | Provide a MySQL 8 endpoint via `E2E_SQL_MYSQL_*` before the final regression, or scope the SQL-storage matrix to PostgreSQL for this milestone | Integration Testing WG | — |
| `registry-center#105` (card registration accepts AgentCards without `supportedInterfaces`) is still open | P2 (registry-side input validation) | The center consumes the shared registry; a poisoned card can break dispatch flows (the SDK consumer side rejects such cards) | Fix agreed with the registry team: enforce `validate_agent_card` on register/update plus discovery filtering; implementation PR still pending | Feature WG (registry) | Pending |
| Execution-observation ingest enforces a strict source identity: a CloudEvent whose `source` does not equal the host URN pinned in `OPENAN_EXECUTION_HOSTS` is rejected with `403 SOURCE_MISMATCH` | Contract observation, not a defect | Host integrators must report with the exact host URN, not a free-form source string | Documented in `e2e/.env.template`; discovered while provisioning this run's dual-source case | Integration Testing WG | Documentation |

### 3.3 Defect Trend

OC-origin defects: 1 filed in this milestone (#232), 1 closed and verified this round, 0 remaining. The executable surface grew from 59 nodes (12-04 baseline, SQL legs all gated) to 74 nodes across two invocations, with no new failure introduced.

---

## 4. Non-Functional Test Results

### 4.1 Performance

Single-run observations (n = 1, full-suite invocation, 2026-12-07); no distribution claims. Wall clock per file, including per-case polling and self-started disposable centers:

| Test file (cases) | Outcome | This run | Conclusion |
|------|------|------|------|
| test_sandbox_verify.py (15) | 15 pass | 32.8 s | Fastest per-case bulk |
| test_execution_observation.py (4) | 4 pass | 4.0 s | Includes dual-source ingest and cursor replay |
| test_storage_profiles.py (9 nodes) | 5 pass / 4 skip | 94.6 s | SQL legs dominate; slowest single case 26.1 s (restart + dedup on PostgreSQL) |
| test_retrieval_profiles.py (12 nodes) | 9 pass / 3 skip | 114.2 s | Pipeline + fallback profiles, includes model-stub roundtrips |
| test_cluster_replay.py (4 nodes) | 2 pass / 2 skip | 64.2 s | Two-replica centers on shared PostgreSQL; slowest case 37.6 s |
| test_workflow_generation_profiles.py (5 nodes) | 4 pass / 1 skip | 59.7 s | Restart-survival on file + PostgreSQL |
| Whole suite | 73 pass / 16 skip | 552.7 s (0:09:12) | Acceptable for a daily full run; +SQL legs ≈ +3 min over the file-only baseline |
| api-channel-005 (second invocation) | 1 pass | 6.7 s | Disposable SQL center boot + full card-management contract |

### 4.2 Stress and Capacity

Not executed this round (no capacity threshold defined for this component in the 26-winter plan); concurrency correctness is covered by the batch-ingest and dual-source cases.

### 4.3 Long-Duration Stability (7×24h)

Not executed this round.

### 4.4 Reliability and Fault Injection

| Fault scenario | Expected behavior | Actual result | Conclusion |
|---------|---------|---------|------|
| SQL outage during operation | Fail closed; startup without the database refuses to serve | `test_storage_startup_and_sql_outage_fail_closed[postgresql]` **passed** against real PostgreSQL behind the suite's connection gate | Verified on the real backend (previously environment-gated) |
| Lost dispatch owner | Reconciliation without redispatch | `test_lost_dispatch_owner_requires_reconciliation_without_redispatch[postgresql]` **passed** | Verified on shared PostgreSQL storage |
| Duplicate batch replay | Idempotent dedup | `test_observation_survives_restart_and_deduplicates[postgresql]` **passed** | Verified across a backend restart |

### 4.5 Security

Session, bearer/cookie revocation, admin-session enforcement on card management, TLS/transport and legacy-auth gating are exercised as functional cases (all green). Vulnerability scanning and prompt-injection filtering are out of this round's scope. Credential hygiene: all secrets are session-generated into an untracked `e2e/.env`, the model-stub key is injected by environment variable, and no secret appears in test code or in this report.

### 4.6 Compatibility

| Dimension | Coverage result | Conclusion |
|------|---------|------|
| Storage backends (file / PostgreSQL / MySQL) | file + PostgreSQL executed and green; MySQL environment-gated | Partial — see 3.2 |
| OS / K8s | Windows execution host, single-process deployments; no K8s matrix this round | Out of scope for this component's CSV |

---

## 5. Coverage and Requirement Traceability

| Metric | Value | Target | Met |
|------|------|------|---------|
| Case rows with an automated counterpart | 47/47 (100%) | 100% | Yes |
| Case rows executed and green | 47/47 (100%) | P0/P1 = 100% | Yes |
| API surface coverage (by OpenAPI paths) | Not measured this round (no published OpenAPI inventory for this component) | ≥80% | Not assessed |

Every row in `testcases-orchestration-center.csv` maps to one automated case (the `Automated Test` column); the 47 rows resolve to 89 pytest nodes — rows with storage/TLS variants expand into parametrized legs — and api-channel-005's node ran in the second invocation (deselected in the first).

---

## 6. Quality Metrics Summary (Release Decision Input)

| Metric | Value | Notes |
|--------|------|------|
| Case execution rate / pass rate (overall, P0, P1, P2) | 100% / 100% / 100% / 100% / 100% | Two invocations; every row has an executed green leg |
| Remaining defects (by severity) | P0 0, P1 0, P2 0, P3 0 | #232 verified closed; #105 belongs to registry-center and does not block this suite |
| Variant-level gap | 14 MySQL storage legs | Environment prerequisite, not a row failure |
| Automation rate | 100% (47/47) | P0/P1/P2 all 100% |
| Flaky rate | 0% | The 59 file-profile nodes produced identical verdicts on 2026-12-04 and 2026-12-07; the SQL legs are single-run |
| Zero-residue check | Pass | Registry 0 cards, 0 leftover `fit_oc_*` / disposable databases, all ports released, product checkout tracked files restored, `e2e/.env` deleted |

---

## 7. Conclusions and Recommendations

- [x] Meets FIT exit criteria (Framework §8.2) for the RC0 stage: **P0/P1 = 100% (5/5 + 34/34), 0 failures**
- [ ] Meets SIT exit / release entry criteria — no SIT rows in this component's table; cross-component SIT is reported separately
- [x] **P0/P1 pass rate 100% achieved in RC0** on current `main`, including the two previously environment-blocked cluster rows (executed on PostgreSQL) and api-channel-005 (executed on a disposable SQL center with self-registration)

**Path to keeping P0/P1 at 100% through the final regression:**

1. **api-channel-005 unblock recipe (verified this round, 6.7 s):** run a center with `PERSISTENCE_MODE=postgresql` + `POSTGRES_*` connection env + `auth.register.enabled=true`, complete the admin bootstrap password change once (SQL-mode centers force `must_change_password` on first login), then point `ORCHESTRATION_CENTER_URL` at it for this case. The final-regression deployment notes should keep this recipe.
2. **MySQL variants (14 legs):** provide a MySQL 8 endpoint via `E2E_SQL_MYSQL_*` before the final regression, or record a WG decision scoping the SQL-storage matrix to PostgreSQL for 26-winter. Row-level P0/P1 does not depend on this.
3. **Re-run on main as it moves:** the center, registry and SDK are all still evolving (SDK PR #35 rewrites execution/reporting and will need a re-validation of the observation chain).

---

## 8. Review Record

| Item | Content |
|----|------|
| Review date | Pending |
| Attendees | Integration Testing WG / Feature WG (Orchestration Center) |
| Sign-off | Pending |
| Review comments | Pending |

---

## Appendix

- Evidence (local run artifacts): structured session log `e2e/evidence/orchestration-center/test-run.log` (sessions of 2026-12-07: 09:45:27→09:54:40 full suite, 73/16/0; 10:01:43→10:01:50 SQL-center invocation, 1/0/0); console captures of both invocations and of the environment teardown.
- Reproduction (top-level of the `integration-test` checkout): `& <oc-venv-python> -m pytest e2e\orchestration-center -q` (full suite, requires `e2e/.env` per `e2e/.env.template` + the loopback registry/center described in 1.3); `& <oc-venv-python> -m pytest e2e\orchestration-center -q -k test_card_management_uses_admin_session_and_preserves_registry_key` with `ORCHESTRATION_CENTER_URL` pointing at the SQL-mode center.
- Case table: [testcases-orchestration-center.csv](../../plans/26-winter/testcases-orchestration-center.csv) · Environment contract: [e2e/.env.template](../../../e2e/.env.template) · SQL-database contract: `e2e/framework/sql_databases.py` (`E2E_SQL_POSTGRESQL_*` / `E2E_SQL_MYSQL_*`)
- Related issues: `orchestration-center#232` (closed, verified), `registry-center#105` (open, registry-side)
