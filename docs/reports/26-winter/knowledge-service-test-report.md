# Knowledge Service Test Report

> Version: v0.2 | Date: 2026-12-04 | Prepared by: sunyi | Review status: Pending review
> Related test plan: [docs/plans/26-winter/knowledge-service-test-plan.md](../../plans/26-winter/knowledge-service-test-plan.md) | Version milestone: `26-winter`
> Archive path: `docs/reports/26-winter/` (merged via PR after passing Integration Testing WG review)
> Revision: v0.2 re-runs the full suite on 2026-12-04 against the same deployment (three consecutive runs, 33 passed / 3 skipped), refreshes every timing in Section 4 with per-case wall clock, corrects the delete-failure cause in 3.2, and records one new observation (a graph-backed base is listed as a document base).

---

## 1. Test Overview

### 1.1 Test Objects and Versions

| Component | Repository | Version under test (tag/image digest) | Notes |
|------|------|---------------------------|------|
| Knowledge Service backend | `knowledge-service` (repository awaiting creation, see `integration-test#21`) | `26-winter` milestone build deployed by the Integration Testing WG; image digest not published | FastAPI service, base path `/api/knowledge-service/v1`, port 8091 |
| Knowledge Service web | `knowledge-service` | Same build as the backend | Vue 3 build served by nginx, port 8080, same-origin API proxy |
| PostgreSQL | dependency | PostgreSQL 16 + pgvector 0.8.7 (per the deployment bundle) | Metadata, chunks, vectors |
| OpenSearch | dependency | OpenSearch 2.19.6 with the IK analyzer (per the deployment bundle) | Keyword retrieval |
| Model endpoints | external | Real endpoints registered in model management (LLM, embedding, reranker) | Not part of the object under test |

### 1.2 Test Scope

Executed per the plan's FIT scope: knowledge base and directory lifecycle, document ingestion and parsing across six formats, chunk reading, keyword and hybrid retrieval, retrieval workflow lifecycle, chat (streamed and buffered) with its query traces, model registry, graph ontology and extraction contract, and the concurrency correctness cases, plus the deployment liveness check. Actual execution deviates from the plan as follows:

| Deviation | Reason | Impact |
|------|------|------|
| All 35 FIT cases are automated; 34 of 37 planned cases were executed and 3 were skipped | Two graph cases need a base that extracted successfully, and the shipped deployment cannot extract at all (Section 3.2); SIT-002 needs a harness-driven restart | Case-level execution coverage is 92%; the pass rate below describes the executed set only |
| Graph extraction is asserted as a contract, not as a success | Both bundled operators end at `status=103`, so the case checks what the API promises either way | The graph domain is not accepted this round; the acceptance criterion is in Section 7 |
| Document format coverage is complete, but only one document per format is ingested | The matrix proves the pipeline accepts each format, not that every layout of each format parses correctly | Layout edge cases stay in the deferred set |
| Concurrency is asserted for correctness only, with no latency threshold | A shared environment cannot produce capacity numbers | Section 4 reports single-run observations; capacity stays with a dedicated deployment |
| SIT executed against the deployed instance, not a harness-owned cold start | The execution host cannot start or restart a Compose deployment | SIT-002 (volume persistence across restart) is skipped, SIT-001 is a liveness check on the deployed instance |
| No fault-injection or 7×24h stability run | Out of the FIT layer and needs a deployment and a time window this round did not have | Section 4 records them as not executed, with the reason |

### 1.3 Test Environment

| Item | Value |
|----|------|
| Deployment mode | Offline Compose (single host, `docker compose up --wait`) |
| K8s / Helm version | Not used by this component; it ships a Compose deployment (one Compose project, four services) |
| Cluster size | Single host, allocation provided by the Integration Testing WG |
| LLM dependency | Real endpoint registered in model management (LLM, embedding, reranker); no mock mode used |
| External database | PostgreSQL 16 with pgvector 0.8.7, plus OpenSearch 2.19.6 |
| Sample agents | Not applicable — this component exposes REST APIs and does not host agents |

### 1.4 Execution Period and Personnel

| Item | Content |
|----|------|
| Execution period | 2026-11-18 ~ 2026-12-04 |
| Executor | sunyi |
| Test owner | sunyi |

---

## 2. Case Execution Results

### 2.1 Overall Data

| Metric | Value | Target | Met |
|------|------|------|---------|
| Number of planned cases | 37 (FIT 35, SIT 2); automated: 37 (FIT 35, SIT 2) | — | — |
| Case execution rate | 92% (34 of 37 executed, 3 skipped with a recorded reason) | =100% | No — see the skips below |
| Case pass rate (overall) | 100% of executed cases (34 passed, 0 failed) | FIT ≥95% | Yes |
| P0 pass rate | 100% (13/13 executed; SIT-002 skipped) | =100% | Yes |
| P1 pass rate | 100% (17/17 executed; graph-003 and graph-004 skipped) | =100% | Yes |
| P2 pass rate | 100% (4/4) | ≥80% | Yes |
| Failed case archiving rate (issue + `skip-temporarily`) | Not applicable — no failures in this run | =100% | Not applicable |

Every planned case now has an automated counterpart. The three skips are capability gaps, not product verdicts: two graph cases need a base whose extraction succeeded, and the shipped deployment cannot extract (Section 3.2); SIT-002 needs a restart the execution host cannot perform.

### 2.2 Layered Results

| Layer | Executed | Passed | Pass rate | Notes |
|------|--------|------|--------|------|
| FIT | 33 (+2 skipped) | 33 | 100% of executed | Knowledge base, directory, document (6 formats), operators, retrieval, system info, request-id, workflow lifecycle, chat (streamed and buffered) with traces, model registry, ontology, extraction contract, export/import and concurrency (correctness) |
| SIT | 1 (+1 skipped) | 1 | 100% of executed | SIT-001 ran as a liveness and read-path check on the deployed instance; SIT-002 needs a harness-driven restart and is skipped with the reason recorded |
| A2A-T protocol conformance | 0 | 0 | — | Not applicable: the component has no A2A-T surface (no AgentCard, no Task T/Negotiation T) |
| Deployment modes (install/upgrade/rollback) | 1 | 1 | 100% | Offline Compose only; online Helm is not a delivery mode of this component |

### 2.3 Automation and Execution Layer Statistics

| Metric | Value |
|------|------|
| Automation rate (P0/P1 require 100%) | FIT 100% (35/35) — P0 100% (12/12), P1 100% (19/19), P2 100% (4/4) |
| Number of smoke / full / slow cases | smoke 8, full 25, slow 3 |
| Number of cases marked `skip-temporarily` (each must reference an issue) | 0 |

Execution layer mapping: `smoke` = the eight fast lifecycle, model and observability cases run on every change; `full` = the 25 cases that ingest documents or answer questions, run per daily build; `slow` = the three concurrency cases, run on demand. Every module now carries an explicit `execution(...)` marker, so the split is enforced by the runner instead of being a convention.

Two suite-side robustness fixes were required by the 2026-12-04 run and are part of this version: the workflow cases now select a bindable base by `tableName` prefix instead of `type` (the listing mislabels graph-backed bases, see 3.2), and the chat and parallel-chat cases publish their own retrieval flow when the stack has none instead of borrowing one, so every case runs on a fresh deployment.

### 2.4 Failed Case List

None failed. Three cases were skipped, each with the reason recorded in the run log:

| Case | Reason |
|------|------|
| `graph-003` graph query and entity edit | Needs a graph base whose extraction succeeded; the shipped deployment ends every extraction at `status=103` (Section 3.2) |
| `graph-004` graph export and re-import | Same precondition as `graph-003` |
| `SIT-002` data survives a restart | Needs a harness-driven restart; the execution host cannot restart the deployment |

---

## 3. Defect Statistics

### 3.1 Defect Overview

| Severity | New | Closed | Remaining | SLA compliance (Framework §9.1) |
|--------|------|--------|------|--------------------------|
| P0 | 0 | 0 | 0 | 24h response / fix in current release |
| P1 | 0 | 0 | 0 | 3 business days |
| P2 | 0 | 0 | 0 | Next release |
| P3 | 0 | 0 | 0 | Scheduled as needed |

No defect has been filed yet. Ten observations from black-box probing are recorded in 3.2 and are pending Feature WG confirmation before they are filed as issues. The first two rows are the ones that change a verdict: they decide whether the graph domain and the long buffered answer can be accepted.

### 3.2 Remaining Defects and Risks

| Issue | Severity | Impact | Workaround | Risk acceptor | Latest fix version |
|-------|--------|------|---------|-----------|-------------|
| Graph extraction never completes in the shipped deployment: both bundled operators (`-6` general, `-5` professional) accept the job with 202, the base jumps from `status=1` to `status=103`, and `failReason` reads 「图谱生成失败：算子执行异常」 | P1 (feature unusable) | The whole graph domain is unverifiable end to end: no graph is produced, so query, entity editing, export and import cannot pass on real content | None on the API surface; the operator side has to be fixed or its runtime dependency provided | Feature WG | Pending triage |
| The graph base left behind by that failure cannot be deleted because a related asset still references it: `DELETE /knowledge-bases/{id}` answers 409, and the body carries the generic `knowledge_base_not_empty` code, so a cross-asset reference looks exactly like a document child that is still attached | P2 (cleanup) | After every failed extraction operators are left with a graph base they cannot remove, and neither the console nor the API shows which asset holds the reference | Detach the referencing asset first; no endpoint lists the holders of a reference, and both preconditions share one code, so a 409 cannot tell an operator which one fired | Feature WG | Pending confirmation |
| A base created from a graph schema is listed by `GET /workflows/knowledge-bases` as `type=document`, while `POST /workflows` refuses it with 422 `unsupported_knowledge_base_type` | P2 (status surface) | A caller that binds the base the listing offered is rejected without warning, and no field in the listing matches the rule the service applies | Match on the `tableName` prefix (`graph_` / `doc_`) instead of `type` — what this suite now does | Feature WG | Pending confirmation |
| Import format list: the README documents 3 formats, while the split-operator API accepts 8 extensions | P3 (documentation) | Test scope and format matrix are planned from the wrong list | Read `GET /operators/available?module=text_split` for the real list | Feature WG | Next documentation update |
| A rejected upload answers 422 with an internal `{RetCode...}` representation instead of `application/problem+json` | P3 (error hygiene) | Clients cannot parse the error uniformly | Treat 4xx generically | Feature WG | Next release |
| `PATCH /knowledge-bases/{id}/documents` answers `{"moved": n}` but the document's `parentPath` keeps its old value | P2 (data consistency) | List and filter by path can report the old location | Re-read the directory tree instead of `parentPath` | Feature WG | Pending confirmation |
| A graph knowledge base with `status=103` is summarised as both 「可正常检索」 and 「生成失败」 | P2 (status surface) | Operators cannot tell whether the base is usable | Read `status` directly | Feature WG | Pending confirmation |
| `GET /knowledge-bases/{id}/documents/{doc}/content` sets no `Content-Disposition` | P3 | Download uses a URL-derived file name | None needed for API clients | Feature WG | Next release |
| Two models of the same kind are flagged `isDefault: true` | P2 (configuration) | Default-model selection is ambiguous for the caller | Pin the model id explicitly | Integration Testing WG | Environment configuration |
| `/tasks*` routes exist in the source but are not mounted; calls answer 404 | P3 (dead surface) | A client generated from the source will call a 404 | Do not call `/tasks` | Feature WG | Next release |
| A long answer on the buffered `POST /query` path is cut at 60 s by the bundled nginx (`proxy_read_timeout`) and answers 504 | P3 (deployment default) | Callers cannot tell a slow answer from a broken one, and the work is lost | Use the streamed path, which holds the connection open with frames | Feature WG | Next release |

### 3.3 Defect Trend (optional)

Not applicable for the first report of this component: no defect has been filed, so there is no discovery or closure trend yet.

---

## 4. Non-Functional Test Results

### 4.1 Performance

Single-run observation (n = 1) from the 2026-12-04 run; no baseline exists for this component yet, and the numbers are not a distribution. Each row is the wall clock of one case in the recorded run, including the client-side polling that case performs; the three skipped cases carry no timing.

| Key interface/scenario | P50 | P95 | P99 | Baseline (previous version) | This run | Conclusion |
|--------------|-----|-----|-----|----------------|------|------|
| [FIT-knowledge-service-chat-001] Ask a question over SSE | not measured | not measured | not measured | none | 11.07 s | Slowest case of this run |
| [FIT-knowledge-service-chat-002] Ask a question without streaming | not measured | not measured | not measured | none | 8.99 s | Baseline recorded |
| [FIT-knowledge-service-chat-003] Read the trace of one question | not measured | not measured | not measured | none | 18.67 s | Slowest case of this run |
| [FIT-knowledge-service-dir-001] Delete a directory and keep its documents under the default folder | not measured | not measured | not measured | none | 2.35 s | Baseline recorded |
| [FIT-knowledge-service-dir-002] Create nested directories and rename one | not measured | not measured | not measured | none | 0.89 s | Baseline recorded |
| [FIT-knowledge-service-dir-003] Move an ingested document to another directory | not measured | not measured | not measured | none | 2.44 s | Baseline recorded |
| [FIT-knowledge-service-doc-001] Ingest a Markdown document end to end | not measured | not measured | not measured | none | 2.16 s | Baseline recorded |
| [FIT-knowledge-service-doc-002] Ingest a DOCX with a merged-cell table | not measured | not measured | not measured | none | 2.09 s | Baseline recorded |
| [FIT-knowledge-service-doc-003] Ingest the remaining supported formats (txt, html, csv, xlsx, pptx, pdf) | not measured | not measured | not measured | none | 11.55 s | Slowest case of this run |
| [FIT-knowledge-service-doc-004] Page through the chunks of one document | not measured | not measured | not measured | none | 2.36 s | Baseline recorded |
| [FIT-knowledge-service-doc-005] Search chunks by keyword across a knowledge base | not measured | not measured | not measured | none | 2.22 s | Baseline recorded |
| [FIT-knowledge-service-flow-001] Create a retrieval workflow and pass precheck | not measured | not measured | not measured | none | 0.92 s | Baseline recorded |
| [FIT-knowledge-service-flow-002] Publish a workflow, use it in chat, then unpublish | not measured | not measured | not measured | none | 1.00 s | Baseline recorded |
| [FIT-knowledge-service-flow-003] Save the canvas draft and read it back unchanged | not measured | not measured | not measured | none | 0.75 s | Baseline recorded |
| [FIT-knowledge-service-flow-004] List workflows and export one | not measured | not measured | not measured | none | 1.23 s | Baseline recorded |
| [FIT-knowledge-service-graph-001] Define a graph ontology and read it back | not measured | not measured | not measured | none | 0.69 s | Baseline recorded |
| [FIT-knowledge-service-graph-002] Submit a graph extraction against a bound ontology | not measured | not measured | not measured | none | 6.21 s | Baseline recorded |
| [FIT-knowledge-service-graph-003] Query the graph and edit one entity | not measured | not measured | not measured | none | — | Skipped — see 2.4 |
| [FIT-knowledge-service-graph-004] Export a graph and import it into a new graph knowledge base | not measured | not measured | not measured | none | — | Skipped — see 2.4 |
| [FIT-knowledge-service-kb-001] Create a document knowledge base and read it back | not measured | not measured | not measured | none | 0.60 s | Baseline recorded |
| [FIT-knowledge-service-kb-002] Update a knowledge base and read it back | not measured | not measured | not measured | none | 0.77 s | Baseline recorded |
| [FIT-knowledge-service-kb-003] Page through the knowledge base list and read the stats | not measured | not measured | not measured | none | 0.68 s | Baseline recorded |
| [FIT-knowledge-service-kb-004] Delete an empty knowledge base | not measured | not measured | not measured | none | 0.60 s | Baseline recorded |
| [FIT-knowledge-service-model-001] Register a model with an API key and read it back | not measured | not measured | not measured | none | 0.56 s | Baseline recorded |
| [FIT-knowledge-service-model-003] Disable a model and enable it again | not measured | not measured | not measured | none | 0.85 s | Baseline recorded |
| [FIT-knowledge-service-obs-003] Correlate a request with the backend log by request id | not measured | not measured | not measured | none | 0.09 s | Baseline recorded |
| [FIT-knowledge-service-ops-001] Read the operator catalogue and export one package | not measured | not measured | not measured | none | 0.90 s | Baseline recorded |
| [FIT-knowledge-service-perf-001] Upload five documents concurrently into one knowledge base | not measured | not measured | not measured | none | 3.40 s | Baseline recorded |
| [FIT-knowledge-service-perf-002] Run five chat sessions concurrently over one published flow | not measured | not measured | not measured | none | 26.72 s | Slowest case of this run |
| [FIT-knowledge-service-perf-003] Run five concurrent retrieval calls against one knowledge base | not measured | not measured | not measured | none | 2.63 s | Baseline recorded |
| [FIT-knowledge-service-retrieval-001] Retrieve chunks with vector and keyword search | not measured | not measured | not measured | none | 2.40 s | Baseline recorded |
| [FIT-knowledge-service-retrieval-002] Compare vector and keyword retrieval for one question | not measured | not measured | not measured | none | 2.66 s | Baseline recorded |
| [FIT-knowledge-service-retrieval-003] Honour the top_k bound and the base filter | not measured | not measured | not measured | none | 4.74 s | Baseline recorded |
| [FIT-knowledge-service-sys-001] Read system info and the model option lists | not measured | not measured | not measured | none | 0.42 s | Baseline recorded |
| [SIT-knowledge-service-001] Cold start the Compose deployment and reach healthy | not measured | not measured | not measured | none | 0.26 s | Baseline recorded |
| [SIT-knowledge-service-002] Restart the deployment and cycle volumes (keep vs wipe) | not measured | not measured | not measured | none | — | Skipped — see 2.4 |
| Whole FIT suite | — | — | — | none | 138.28 s for 36 cases | Three consecutive runs: 138.28 / 132.42 / 123.83 s; acceptable for the daily build |

Two caveats when comparing against the 2026-11-25 version of this table: the rows are per case rather than per sub-step, and on a stack that has no published retrieval flow the session setup (create a base, ingest the sentinel document, publish a flow) is charged to `chat-001`.

### 4.2 Stress and Capacity

| Scenario | Capacity metric | Result | Conclusion |
|------|---------|------|------|
| Concurrent ingestion, chat and retrieval (N = 5, thread pool) | Correctness only, no latency threshold | All three bursts green: five uploads in 3.40 s with no task dropped, five chat streams in 26.72 s with no cross-talk, five retrievals in 2.63 s each returning evidence | Capacity still needs a dedicated deployment; this run answers "does it stay correct", not "how much does it carry" |
| Large corpus ingestion | Not executed | — | Deferred: same reason |

### 4.3 Long-Duration Stability (7×24h)

| Metric | Result | Threshold | Conclusion |
|------|------|------|------|
| P0/P1 failure count | Not executed | 0 | Not executed in this round |
| Memory/handle growth | Not executed | See the specialized test plan | Not executed in this round |
| Performance degradation | Not executed | See the specialized test plan | Not executed in this round |

### 4.4 Reliability and Fault Injection

| Fault scenario | Expected behavior | Actual result | Conclusion |
|---------|---------|---------|------|
| Network failure | Graceful degradation / auto-recovery | Not executed — no control over the network of the deployment | Deferred to the exception case set |
| LLM unavailable | Clear error code, no partial output | Not executed — the endpoint is provider-managed | Deferred |
| Dependent service failure | Degradation per design, state consistent after recovery | Partially covered: a graph base in a failed extraction state remains readable and does not block other operations | Observation only |

### 4.5 A2A-T Protocol Conformance and Interoperability

| Item | Result | Conclusion |
|----|------|------|
| Task-T/Negotiation-T/Notification-T/Authorization-T four message types: dual-transport consistency between JSON-RPC and HTTP+REST | Not applicable | The component exposes REST only; it is not an A2A-T peer |
| Python SDK ↔ Java SDK interoperability | Not applicable | No SDK in this feature |
| Protocol version compatibility (e.g., v1.0/v1.1) | Not applicable | Same reason |

### 4.6 Security

| Item | Result | Conclusion |
|----|------|------|
| Vulnerability scanning (requirement: no Critical; every High has a fix plan + risk acceptance) | Not executed in this round | To be scheduled with the release-level scan |
| mTLS / JWS validation (including jku allowlist fail-closed) | Not applicable | No mTLS or JWS in this component |
| Authorization-T authorization verification | Not executed | Session and CSRF behaviour was exercised incidentally by the API calls, not as a security case |
| Content security (prompt injection filtering) | Not executed | Depends on the model endpoint; deferred |

Credential hygiene was verified by inspection: the account is read from the environment only, and no secret appears in the test code, fixtures, or reports.

### 4.7 Compatibility

| Dimension | Coverage result | Conclusion |
|------|---------|------|
| K8s version × OS × database backend × browser | Single deployment mode (offline Compose, one Linux host, PostgreSQL 16 + pgvector, OpenSearch 2.19.6); no browser matrix | Partially covered; the matrix stays open |

---

## 5. Coverage and Requirement Traceability

| Metric | Value | Target | Met |
|------|------|------|---------|
| Requirement coverage (approved requirements with corresponding executed cases) | 100% traced (every case row links `integration-test#21`); 34 of 37 cases executed | 100% | Partial — traced yes, executed 92% |
| Integration test API coverage (counted by OpenAPI paths) | 63% (38 of 60 live paths) | ≥80% | No |
| Module UT line coverage | Not applicable — the module repository does not exist yet | ≥70% (core ≥80%), no downward trend | Not applicable |

Uncovered API surface by domain: graph knowledge-base sub-resources (9 paths — they need a successful extraction, see Section 3.2), operators (5 of 9 — the catalogue, type list, template and availability probe are covered, management and export are not), models (2), operators/import and graph-schema import (2), document retry (1), auth status, logout, password (3), plus `/login`, `/me`, `/status`. `/tasks` (6 paths) is excluded from the denominator because it is not mounted.

---

## 6. Quality Metrics Summary (Release Decision Input)

| Metric | Value | Notes |
|--------|------|------|
| Case execution rate / pass rate (overall, P0, P1) | 92% / 100% / 100% / 100% | 34 of 37 planned cases executed and green; 3 skipped with a recorded reason |
| Defect density | 0 filed; 10 observations pending confirmation | The graph extraction failure is the one proposal that blocks a domain verdict |
| Remaining defects (by severity) | P0 0, P1 0, P2 0, P3 0 | Observations are proposed P1/P2/P3 candidates in 3.2 |
| Automation rate | 100% FIT (35/35); P0 100%, P1 100%, P2 100% | Every planned case, FIT and SIT, has an automated counterpart |
| Flaky rate (inconsistency ratio on case reruns) | 0% | The suite produced identical verdicts on three consecutive full runs (33 passed, 3 skipped each time) |
| Coverage | API 63%, case-level 92% | See Section 5 |

---

## 7. Conclusions and Recommendations

- [ ] Meets FIT exit criteria (Framework §8.2)
- [ ] Meets SIT exit / release entry criteria (Framework §8.3)
- [x] Conditional pass (conditions and remaining items: fix the graph extraction operators so a graph can be produced end to end and the nine graph knowledge-base paths can run; execute `graph-003`, `graph-004` and SIT-002 on a deployment the harness owns; obtain capacity numbers for the concurrency cases on a dedicated environment; risk acceptor: Feature WG + Integration Testing WG; latest closure version: 26.12)

**Conclusions and recommendations**: the executed set is green — 33 FIT cases and 1 SIT case pass, no failures, and three consecutive runs produced identical verdicts — so the knowledge base, directory, document (six formats), operator catalogue, retrieval core path, retrieval workflow lifecycle, chat (streamed and buffered, with the query trace they leave), model registry, ontology lifecycle, the extraction contract (accepted, then a stated failure), and concurrency correctness are integration-ready. The graph query, entity-edit and export/import cases could not run, so nothing about that half of the domain is claimed here.

The report cannot recommend Go for two reasons, and both are product-side, not coverage-side:

1. **Graph extraction does not work in the shipped deployment.** Both bundled operators accept the job and end at `status=103` with 「算子执行异常」, so no graph content can be produced. `graph-002` therefore passes as a contract case (accepted, then a stated failure), while `graph-003` and `graph-004` skip. Nine graph knowledge-base paths and the graph half of the requirement cannot be accepted until this is fixed.
2. **Capacity is unmeasured.** The concurrency cases prove correctness under a burst of five, not a throughput figure; that still needs a dedicated deployment so a shared environment is not disturbed.

The remaining uncovered surface (37% of live paths) is operator management, account self-service, and the graph sub-resources that depend on condition 1. Recommendation: conditional pass with the two conditions above; reissue this report with a full run once extraction works, targeting the FIT completion date in the plan (2026-12-15).

---

## 8. Review Record

| Item | Content |
|----|------|
| Review date | Pending |
| Attendees | Integration Testing WG / Feature WG (Knowledge Service) |
| Sign-off | Pending |
| Review comments | Pending |

---

## Appendix

- Evidence links: JUnit XML `e2e/knowledge-service/reports/junit-fit-20261204-1030.xml`; local run command `KS_MARKERS='p0 or p1 or p2' ./run_fit.sh`; test plan [knowledge-service-test-plan.md](../../plans/26-winter/knowledge-service-test-plan.md); case table [testcases-knowledge-service.csv](../../plans/26-winter/testcases-knowledge-service.csv); feature and handover issue `integration-test#21`
- References: [Test Checklist](../../../openan-test-checklist.md), [Framework document](../../../OpenAN%20Integration%20Testing%20Process%20and%20Framework.md)
