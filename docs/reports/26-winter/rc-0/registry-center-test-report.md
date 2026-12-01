# Registry Center Test Report

> Version: 26-winter (main `40086fb`) | Date: 2026-11-30 | Prepared by: XunliYang | Review status: Pending review
> Related test plan: [docs/plans/26-winter/registry-center-test-plan.md](../../../plans/26-winter/registry-center-test-plan.md) | Version milestone: `26-winter`
> Archive path: `docs/reports/26-winter/` (merged via PR after passing Integration Testing WG review)

---

## 1. Test Overview

### 1.1 Test Objects and Versions

| Component | Repository | Version under test (tag/image digest) | Notes |
|------|------|---------------------------|------|
| Registry Center | `project-openan/registry-center` | main `40086fb88fc8d7ee15264a46096e6fe2d2ee8db9` (2026-11-27) | No release tag was nominated for this milestone; the suite ran against the default branch head. |
| Registry Center management app | `registry-center/registry-center-web` (same commit) | Production bundle built from the same commit | Built with Vite 8.0.1; React 18.3.1; framer-motion 12.43.0. |
| Orchestration Center | `orchestration-center` | — | Out of scope. |
| A2A-T SDK | `a2a-t-sdk-python` / `a2a-t-sdk-java` | — | Out of scope. |
| Portal | `openan-portal` | — | Out of scope. |
| Installation & Deployment | `openan-installation` | — | Out of scope; see the separate openan-installation report. |

### 1.2 Test Scope

The scope is the 40 FIT cases of `docs/plans/26-winter/testcases-registry-center.csv` across six subjects: database adaptation (7), third-party databases (7), heartbeat (7), semantic search (6), knowledge graph (7) and the management app (7). Deviations from the plan:

| Deviation | Reason | Impact |
|-----------|--------|--------|
| Every case runs against a registry-center process started on the test host, not a cluster deployment | The run was requested to execute locally without a cluster; the service and its dependencies (PostgreSQL, Milvus Lite, Neo4j, the management app) are started by test fixtures | Deployment, Helm and ingress behaviour are not covered by this run; functional behaviour of the service is unaffected |
| MySQL and GaussDB run from the generic Linux builds on the test host | No container runtime on the host; MySQL 8.0.44 and Neo4j are unpacked under /opt, PostgreSQL from the embedded-postgres binaries | GaussDB has no such build, so 1 case is not executed (see 2.4) |
| The chat and embedding models are deterministic local stand-ins | The cases assert status codes and structure, not model output; the stand-ins return every candidate so that the service-side filter is the only variable | Semantic ranking quality of a real model is not measured |
| The management app cases run in `owner.identity.mode=certificate` | The app sends no bearer token (`registry-center-web/src/service/api.js:22`), so it cannot reach a registry in the compose default `token` mode | Recorded as a finding in 3.2 |
| Three cases outside the case table were added (`third-party-db-004b`, `knowledge-graph-004b`, `mgmt-frontend-006b`) | Each records observed behaviour that contradicts a documented contract, and fails by design until the product changes | Not counted in the planned-case statistics |
| Two MySQL cases assert the configured address through the connection profile and a direct query instead of the startup log | The case table expects the startup log to report the pool with its host:port; the service reports the pool without its address on the success path for all three SQL backends | The address is still verified; the log assertion is weaker than written (see 3.2.1) |

### 1.3 Test Environment

| Item | Value |
|----|------|
| Deployment mode | Neither: one registry-center process per case on the test host (`python -m agent_registry.start`, HTTP, owner isolation disabled, file persistence unless the case states otherwise) |
| K8s / Helm version | Not applicable |
| Cluster size | Single host: openEuler 22.03 LTS-SP3, kernel 5.10.0-182.0.0.95, x86_64, 4 vCPU, 7 GB RAM |
| LLM dependency | mock: local HTTP stand-ins for chat selection and embeddings |
| Runtime | Python 3.12.16, FastAPI 0.163.2, uvicorn (requirements.txt of the commit under test) |
| External database | PostgreSQL 14.25 (embedded binaries, one process-level server); MySQL Community 8.0.44 (generic Linux build, loopback port 13306); SQLite (stdlib); Milvus Lite 3.2.2 with pymilvus 2.6.18; Neo4j Community 5.26.14 on JRE 21.0.13.1 with the APOC 5.26.14 core plugin |
| Browser | Chromium 159.0.8154.6 headless through Playwright 1.65.2 |
| Management app serving | Production bundle served behind a same-origin proxy for `/rest/v1/registry-center/*`, as described in `registry-center-web/README.md` |
| Sample agents | AgentCard fixtures built in `conftest.card()` from the field set the repository's own tests use |

### 1.4 Execution Period and Personnel

| Item | Content |
|----|------|
| Execution period | 2026-11-28 ~ 2026-11-30 (the figures in this report come from the single full run on 2026-11-30) |
| Executor | XunliYang |
| Test owner | XunliYang |

---

## 2. Case Execution Results

### 2.1 Overall Data

Figures in this section count the 40 planned cases only.

| Metric | Value | Target | Met |
|------|------|---------|------|
| Number of planned cases | 40 | — | — |
| Case execution rate | 97.5% (39 / 40) | =100% | No: 1 skipped, no GaussDB server available |
| Case pass rate (overall) | 97.4% of executed (38 / 39); 95.0% of planned | FIT ≥95% | Yes |
| P0 pass rate | 100% (13 / 13) | =100% | Yes |
| P1 pass rate | 100% (15 / 15) | =100% | Yes |
| P2 pass rate | 90.9% of executed (10 / 11); 83.3% of planned | ≥80% | Yes |
| Failed case archiving rate (issue + `skip-temporarily`) | 0% (0 / 1) | =100% | No: no issue has been filed yet |

### 2.2 Layered Results

| Layer | Executed | Passed | Pass rate | Notes |
|------|--------|--------|--------|-------|
| FIT | 39 (of 40 planned) | 38 | 97.4% | 1 skipped; this run |
| SIT | — | — | — | Not in scope of this run |
| A2A-T protocol conformance | — | — | — | Not in scope of this run |
| Deployment modes (install/upgrade/rollback) | — | — | — | Not in scope of this run |

Results by subject (planned cases):

| Subject | Planned | Executed | Passed | Failed | Skipped |
|---------|---------|----------|--------|--------|---------|
| Database adaptation | 7 | 6 | 6 | 0 | 1 (GaussDB) |
| Third-party databases | 7 | 7 | 7 | 0 | 0 |
| Heartbeat | 7 | 7 | 7 | 0 | 0 |
| Semantic search | 6 | 6 | 6 | 0 | 0 |
| Knowledge graph | 7 | 7 | 7 | 0 | 0 |
| Management app | 7 | 7 | 6 | 1 | 0 |
| **Total** | **40** | **39** | **38** | **1** | **1** |

### 2.3 Automation and Execution Layer Statistics

| Metric | Value |
|------|------|
| Automation rate (P0/P1 require 100%) | 100%: all 40 planned cases have automated code in `e2e/registry-center/`; the GaussDB case cannot run without a GaussDB server |
| Number of smoke / full / slow cases | 2 harness smoke cases; 43 full cases; 0 slow cases. No smoke / full / slow tier markers are assigned in the case table |
| Number of cases marked `skip-temporarily` (each must reference an issue) | 0 |
| Automated cases outside the case table | 5: 2 harness smoke cases and 3 defect records (all three fail by design) |
| Duration of the full run | 374.9 s for 45 cases |

### 2.4 Failed Case List

| Case ID | Priority | Failure symptom | Related issue | Status | Evidence (trace/log/screenshot links) |
|----------|--------|---------|-----------|------|------------------------------|
| [FIT-registry-center-mgmt-frontend-006] | P2 | With the backend unreachable, the management app shows "No agents found" and no load-error notice; the notice is a toast that never renders | none filed | open | `.test-output/26-winter-registry-center/junit.xml`; `e2e/registry-center/test_mgmt_frontend.py::test_frontend_006_unreachable_backend_shows_load_error` |

Not executed (environment):

| Case ID | Priority | Reason | Related issue | Status |
|----------|--------|---------|-----------|------|
| [FIT-registry-center-db-adaptation-006] | P2 | GaussDB server not available on the host; no container runtime | none filed | not executed, not marked `skip-temporarily` |

Defect records outside the case table (expected to fail until the product changes):

| Case ID | Failure symptom | Evidence |
|----------|---------|------------------------------|
| FIT-registry-center-third-party-db-004b | In vector-only mode `GET /agent-cards?name=X` answers 500 "Internal server error" | `e2e/registry-center/test_third_party_db.py::test_third_party_db_004b_exact_name_query_in_vector_mode_is_not_a_500` |
| FIT-registry-center-knowledge-graph-004b | On a Neo4j server without the APOC plugin `POST /bulk/nodes` answers a bare 500 with no log line | `e2e/registry-center/test_knowledge_graph.py::test_knowledge_graph_004b_bulk_nodes_without_apoc_is_an_undocumented_500` |
| FIT-registry-center-mgmt-frontend-006b | With the Settings connection mode "Direct IP", the management app lists no agents and shows no error | `e2e/registry-center/test_mgmt_frontend.py::test_frontend_006b_direct_ip_mode_is_blocked_by_cors` |

---

## 3. Defect Statistics

### 3.1 Defect Overview

No issue has been filed for any of the findings below; severity is the test team's proposal and has not been confirmed by the feature owner. The counts cover the seven findings in 3.2; the observation in 3.2.1 is recorded separately because whether it is a defect depends on a decision of the case owner.

| Severity | New | Closed | Remaining | SLA compliance (Framework §9.1) |
|--------|------|--------|----------|--------------------------|
| P0 | 0 | 0 | 0 | — |
| P1 | 1 | 0 | 1 | Response within 3 business days |
| P2 | 4 | 0 | 4 | Fix in the next release |
| P3 | 2 | 0 | 2 | Scheduled as needed |

### 3.2 Remaining Defects and Risks

| Issue | Severity | Impact | Workaround | Risk acceptor | Latest fix version |
|-------|--------|------|---------|-----------|-------------|
| Knowledge graph bulk routes (`/bulk/nodes`, `/bulk/relationships`) call `apoc.create.addLabels` (`agent_registry/knowledge_graph_api/router.py:684`). The APOC plugin is not declared in any deployment file of the repository; without it the routes answer a bare 500 and write no log line | P1 | Bulk load is unusable on a server installed from the documented configuration, and the failure cannot be diagnosed from the response or the log | Install the APOC core plugin in the Neo4j plugins directory and allow `apoc.*` procedures | Pending | Pending |
| The management app shows no toast in the production build: the toast portal is wrapped the wrong way round by `AnimatePresence` (`registry-center-web/src/components/registry_center/index.jsx:909`). Publish success, publish failure and load failure all pass without a notice | P2 | A reviewer gets no confirmation that a publish succeeded, and no signal that the backend is unreachable (the planned case mgmt-frontend-006 fails on this) | Read the row's publish status after the action | Pending | Pending |
| In vector-only mode the exact-name query `GET /agent-cards?name=X` answers 500 (`agent_registry/core.py`, the vector branch of `find_exact` has no guard) | P2 | An exact-name lookup, which the vector index cannot answer, fails instead of reporting the limitation the way the list and detail routes do (503) | Query by organization and name through the detail route | Pending | Pending |
| The management app cannot reach a registry in the compose default `owner.identity.mode=token`: the main-port middleware requires a bearer credential on every registry route, while the app authenticates with a client certificate and sends none (`registry-center-web/src/service/api.js:22`) | P2 | The app returns 401 on every request against the shipped default configuration | Run the registry in certificate identity mode | Pending | Pending |
| The Settings connection mode "Direct IP" of the management app does not work: the registry answers cross-origin reads without CORS headers, so the browser blocks the response and the app shows an empty registry with no error | P2 | A documented connection option is unusable; the failure is silent | Serve the app behind the same-origin gateway | Pending | Pending |
| The "Config info" hint of the heartbeat monitor shows only the sweep interval and the failure threshold, although the health API also returns the detection interval and grace period and the locale defines labels for both (`registry-center-web/src/components/heartbeat_monitor/index.jsx:336-340`) | P3 | Operators cannot read two of the four detection parameters in the UI | Read them from `GET /rest/v1/registry-center/agents/health` | Pending | Pending |
| The review dialog disables the confirm action while the remark is empty; the case table expects a submitted empty remark to be rejected with a failure notice | P3 | None for users; the case text does not match the product | None needed | Pending | Pending |

### 3.2.1 Recorded, pending confirmation

| Observation | Evidence | Decision needed from | Status |
|-------------|----------|---------------------|--------|
| On a successful start the service reports the SQL connection pool without its address (`"<brand> connection pool initialized"`, `agent_registry/persistence/{postgresql,gaussdb,mysql}_storage.py`); the address is only written by the failure path of the pre-check (`persistence/precheck.py:85`). The case table expects the startup log to report the pool "with the configured host:port" for `[FIT-registry-center-db-adaptation-002]` and `[FIT-registry-center-third-party-db-001]`. All three SQL backends behave the same way, so this is not specific to one backend | `test_db_adaptation.py` and `test_third_party_db.py` assert the pool line and verify the address through the connection profile and a query on the configured port instead | Case owner of `docs/plans/26-winter/testcases-registry-center.csv`: is the address in the log a requirement? If yes, this is an eighth finding (proposed P3: the information is available in `etc/conf/db/<brand>.json`); if no, the two case texts should be corrected | Pending confirmation; no issue filed |
| When the vector database is not ready, a registration through the vector path is answered with 409 `Agent '<name>' already exists in organization '<org>'` for a card that was never registered: `MilvusClient.insert_entity` returns `False` without writing when its client is not ready (`common/vector_db/vector_db_client/milvus_client.py`, `_client_ready`), `AgentRegistry.register_with_status` returns that value unchanged (`agent_registry/core.py`), and the register route turns any false result into the duplicate-agent conflict (`agent_registry/server.py`, `_perform_registration` caller). The response and the log describe a conflict, not an outage, so the operator looks for a duplicate instead of at the vector database | Reproduced without a case: starting the `veconly` instance of `[FIT-registry-center-third-party-db-004]` with `pymilvus` installed but no embedded Milvus server, the first `POST /rest/v1/registry-center/agent-cards` of the case answers 409 and the case fails on its first assertion. A vector database that is reachable answers 201 | Case owner (the case table has no entry for an unavailable vector database) | Pending |

### 3.3 Defect Trend (optional)

Not applicable: this is the first execution of this suite against this commit.

---

## 4. Non-Functional Test Results

Not in scope of this run. The case table covers functional integration only; DFX cases are held in the separate DFX table and were not executed.

### 4.1 Performance

| Key interface/scenario | P50 | P95 | P99 | Baseline (previous version) | This run | Conclusion |
|--------------|-----|-----|-----|----------------|------|------|
| AgentCard registration | — | — | — | — | Not measured | Not in scope |
| AgentCard query/semantic search | — | — | — | — | Not measured | Not in scope |
| Workflow execution | — | — | — | — | Not in scope | Not in scope |
| A2A-T negotiation | — | — | — | — | Not in scope | Not in scope |

### 4.2 Stress and Capacity

| Scenario | Capacity metric | Result | Conclusion |
|------|---------|------|------|
| Not in scope | — | — | — |

### 4.3 Long-Duration Stability (7×24h)

| Metric | Result | Threshold | Conclusion |
|------|------|------|------|
| Not in scope | — | — | — |

### 4.4 Reliability and Fault Injection

| Fault scenario | Expected behavior | Actual result | Conclusion |
|---------|---------|---------|------|
| Backend unreachable from the management app | A load-error state | No error is shown; the registry appears empty | Fail (mgmt-frontend-006) |
| Persistence mode changed while the service runs | Change applies on restart only, nothing migrated | As expected | Pass (db-adaptation-007) |
| PostgreSQL database missing at startup | Database created at startup | As expected | Pass (third-party-db-002) |
| Invalid database profile | Rejected before startup | As expected | Pass (third-party-db-006) |
| Knowledge graph disabled | API answers 404 | As expected | Pass (knowledge-graph-006) |

### 4.5 A2A-T Protocol Conformance and Interoperability

| Item | Result | Conclusion |
|----|------|------|
| Task-T/Negotiation-T/Notification-T/Authorization-T four message types: dual-transport consistency between JSON-RPC and HTTP+REST | Not in scope | — |
| Python SDK ↔ Java SDK interoperability | Not in scope | — |
| Protocol version compatibility (e.g., v1.0/v1.1) | Not in scope | — |

### 4.6 Security

| Item | Result | Conclusion |
|----|------|------|
| Vulnerability scanning (requirement: no Critical; every High has a fix plan + risk acceptance) | Not in scope | — |
| mTLS / JWS validation (including jku allowlist fail-closed) | AgentCard signature validation and publication are exercised by db-adaptation-001 with a self-signed certificate; mTLS itself is not exercised | Partial |
| Authorization-T authorization verification | Not in scope | — |
| Content security (prompt injection filtering) | Not in scope | — |

### 4.7 Compatibility

| Dimension | Coverage result | Conclusion |
|------|---------|------|
| Database backend | PostgreSQL 14.25, MySQL 8.0.44, SQLite, Milvus Lite 3.2.2: passed. GaussDB: not executed | Partial |
| Graph database | Neo4j 5.26.14: passed; bulk load needs the APOC plugin (see 3.2) | Pass with a finding |
| Browser | Chromium 159 only | Partial |
| K8s version × OS | Not in scope | — |

---

## 5. Coverage and Requirement Traceability

| Metric | Value | Target | Met |
|------|------|------|---------|
| Requirement coverage (approved requirements with corresponding executed cases) | 39 of the 40 planned cases have an executed automated counterpart | 100% | No: 1 case not executed |
| Integration test API coverage (counted by OpenAPI paths) | Not measured | ≥80% | Not assessed |
| Module UT line coverage | Not measured (unit coverage is not collected by this suite) | ≥70% (core ≥80%), no downward trend | Not assessed |

Case-to-code traceability: every planned case ID appears in the docstring of its test function in `e2e/registry-center/`, and every one of the 40 IDs maps to exactly one test function.

---

## 6. Quality Metrics Summary (Release Decision Input)

| Metric | Value | Notes |
|--------|--------|-------|
| Case execution rate / pass rate (overall, P0, P1) | Execution 97.5%; pass rate of executed cases: overall 97.4%, P0 100%, P1 100% | Planned cases |
| Defect density | Not calculated | 7 findings, no size baseline for this commit |
| Remaining defects (by severity) | P0 0, P1 1, P2 4, P3 2 | Proposed severities, no issue filed |
| Automation rate | 100% of planned cases have automated code | |
| Flaky rate (inconsistency ratio on case reruns) | Not measured systematically. The last two full runs differed only by the two MySQL cases that were added in between (38 / 4 / 3, then 40 / 4 / 1, all cases) | |
| Coverage | Not measured | See Section 5 |

---

## 7. Conclusions and Recommendations

- [ ] Meets FIT exit criteria (Framework §8.2)
- [ ] Meets SIT exit / release entry criteria (Framework §8.3)
- [x] Conditional pass (conditions and remaining items: see below; risk acceptor: pending; latest closure version: pending)

The conditions are procedural (one P2 case not executed, no issue filed yet) and two findings on non-P0 paths; no P0 or P1 case fails.

**Conclusions and recommendations**:

1. The functional behaviour of registry-center at `40086fb` meets the planned contracts for heartbeat, semantic search, knowledge graph (single-node and relation routes), database adaptation (PostgreSQL, MySQL, SQLite, file) and the publish-review flow of the management app: 38 of the 39 executed planned cases pass; all 13 P0 and all 15 P1 cases pass.
2. The run does not meet the exit criteria unconditionally. Before the FIT gate is declared passed:
   - Execute the GaussDB case (P2) on a host that provides a GaussDB server, or mark it `skip-temporarily` with an issue.
   - File issues for the seven findings in 3.2 and link them from 2.4; the failed-case archiving rate is currently 0%.
   - Obtain the case owner's decision on the observation in 3.2.1 (the startup log does not report the pool's address); it is either an eighth finding or a correction of two case texts.
3. For the Go / No-Go decision: the bulk knowledge-graph routes and the management app's error reporting are not usable in the documented default configuration. Neither blocks the P0 and P1 functional paths that were executed, so the recommendation is a conditional pass with those two P1/P2 findings tracked for the next release, subject to the feature owner's confirmation of severity.
4. The suite runs in about six minutes on a single host without a cluster. It is suitable as a per-change gate for the registry-center repository.

---

## 8. Review Record

| Item | Content |
|----|------|
| Review date | Pending |
| Attendees | <Integration Testing WG / Feature WG> |
| Sign-off | |
| Review comments | |

---

## Appendix

- Evidence links: JUnit XML `.test-output/26-winter-registry-center/junit.xml` (local artifact of the run on 2026-11-30); console log of the same run; test plan [docs/plans/26-winter/registry-center-test-plan.md](../../../plans/26-winter/registry-center-test-plan.md); case CSV [docs/plans/26-winter/testcases-registry-center.csv](../../../plans/26-winter/testcases-registry-center.csv)
- Automated suite: `e2e/registry-center/` on this branch. Run from that directory with `pytest -q`; the management app cases need a production build of `registry-center-web` (`RC_WEB_DIST`) and a Playwright browser installation (`PLAYWRIGHT_BROWSERS_PATH`); the knowledge graph cases need `RC_NEO4J_HOME` and `RC_JAVA_HOME`; the MySQL cases need the MySQL 8 generic Linux build under `/opt/rc-mysql` (`RC_MYSQL_HOME`) and set the test server's credential through `RC_MYSQL_PASSWORD`.
- References: [Test Checklist](../../../openan-test-checklist.md), [Framework document](../../../OpenAN%20Integration%20Testing%20Process%20and%20Framework.md)
