# OpenAN 26-winter System Integration Test Report

> Version: 26-winter RC-1 | Date: 2026-12-05 | Prepared by: Junjie Huang | Review status: Pending review
> Post-report update: 2026-12-17 — the parallel-step defect was fixed by orchestration-center #240 and the SIT case was re-enabled; see [§9](#9-post-report-update).
> Related test plan: [system-integration-test-plan.md](../../plans/26-winter/system-integration-test-plan.md) | Version milestone: `26-winter`
> Archive path: `docs/reports/26-winter/` (merged via PR after passing Integration Testing WG review)

---

## 1. Test Overview

### 1.1 Test Objects and Versions

| Component | Repository | Version under test (tag/image digest) | Notes |
| --- | --- | --- | --- |
| Registry Center | `registry-center` | `main` at `13c3e7e` (2026-12-01) | AgentCard registration and discovery (:5000) |
| Orchestration Center backend | `orchestration-center` | `main` at `02ca666e19b964fcc79ad7d3b3f79cf841712c0a` (2026-12-02) | `persistence_mode=file`, `deployment_mode=single` (:5001): PSOP storage, intent-to-PSOP generation, recall, execution, SSE relay, execution records |
| Orchestration Center sample agents | `orchestration-center/samples`, same commit | `main` at `02ca666` | `Host Agent` (:8904); `SPN Domain Agent City1` (:26335) and `City2` (:26336) |
| Workflow execution engine | `workflow-exec-engine` (Python) | `workflow_exec_engine 0.1.2` (installed in the Orchestration Center environment) | DAG scheduling, Negotiation-T loop, event contract |
| A2A-T SDK | `a2a-t-sdk-python` | `a2a_t_sdk 1.2.1` (`a2a_sdk 1.4.0`) | Task-T / Negotiation-T / Authorization-T / Notification-T content |
| mockagent workers | `openan-demo/mockagent` | `main` at `90cf8ad` (2026-12-01) | Gateway :9300 with five stub agents; test dependency, not an object under test |
| Mock LLM | `e2e/system-integration/utils/mock_llm/` | Test package at `integration-test` `90f68c9`, branch `sit/26w-realization-rewrite` | Test infrastructure; deterministic LLM responses |
| Portal | `openan-portal` | Not tested | Out of scope |
| Installation & Deployment | `openan-installation` | Not tested | Out of scope |

No release tag exists on the commits under test; the versions are therefore given as branch and commit.

### 1.2 Test Scope

This report covers the release-level System Integration Testing (SIT) scope of the five business scenarios in the 26-winter plan: the published closed loops verified on the OpenAN components that actually realize them.

| Scenario | Description | Cases | Priority distribution | Specification |
| --- | --- | --- | --- | --- |
| S1 | SPN dedicated-line complaint, single city: orchestration-driven execution and direct invocation, with and without negotiation | 9 | P0 3 / P1 5 / P2 1 | [S1](../../plans/26-winter/sit-specs/spn-line-diagnosis.md) |
| S2 | SPN dedicated-line complaint, cross-city full process: parallel diagnosis, aggregation, negotiation outcomes, Authorization-T / Notification-T lifecycle | 9 | P0 2 / P1 5 / P2 2 | [S2](../../plans/26-winter/sit-specs/spn-line-full-process.md) |
| S3 | Cross-domain collaborative complaint handling without a pre-coded workflow: generation, recall, intent-driven execution | 8 | P0 2 / P1 4 / P2 2 | [S3](../../plans/26-winter/sit-specs/cross-domain-complaint.md) |
| S4 | Home broadband complaint handling: branch workflows, three workers per branch, closure or expert handoff | 7 | P0 3 / P1 3 / P2 1 | [S4](../../plans/26-winter/sit-specs/complaint-handling.md) |
| S5 | Intent-driven RAN energy saving: Task-T request, validation and Negotiation-T with the RAN worker | 4 | P0 2 / P1 2 / P2 0 | [S5](../../plans/26-winter/sit-specs/intent-energy-saving.md) |
| S6 | Cross-domain fault handling (P&E + wireless) | 0 | - | Registered in [sit-scenarios.md](../../plans/26-winter/sit-scenarios.md) §3; no OpenAN realization |

Total: 37 cases (P0 12 / P1 19 / P2 6), of which 12 are `smoke`, 22 are `full` and 3 are `slow` real-LLM variants.

**In scope**: realization of each published closed loop; deterministic assertions on HTTP envelopes, SSE frame sequences, A2A task states and artifacts, execution records, registry cards and Mock LLM captures; the exception paths the components define; three non-gating real-LLM variant cases with structure-only assertions.

**Out of scope**: single-module FIT behavior; A2A-T protocol conformance and cross-language SDK interop; published business systems without an OpenAN component (call centers, process centers, element management systems, network elements, operator deployment tiers); openan-demo's own behavior; UI; performance, capacity, 7x24h stability, security and compatibility benchmarks.

**Deviation from the plan**: none. No case was trimmed; every planned case was executed in the mode it belongs to.

### 1.3 Test Environment

| Item | Value |
| --- | --- |
| Deployment mode | Environment-provided local stack on one Linux host, started by `e2e/system-integration/start_sit_stack.sh`: Registry Center, Orchestration Center, sample agents, mockagent gateway, Mock LLM. No Kubernetes and no Helm |
| K8s / Helm version | Not applicable |
| Cluster size | Single host `linux-openan-test-0002`: Debian GNU/Linux 12, kernel 6.1.0-35-amd64, 4 vCPU, 15 GiB RAM |
| LLM dependency | 34 Mock LLM cases: test-owned Mock LLM (`SIT_LLM_MODE=mock`). 3 real-LLM cases (`SIT_LLM_MODE=real`): `zhipu/glm-5.4` through an OpenAI-compatible gateway, used by the Orchestration Center and the sample agents |
| External database | None (`persistence_mode=file`, `deployment_mode=single`) |
| Python | 3.12 for every component and the test process (virtual environments) |
| Sample agents | Orchestration Center samples `Host Agent` (:8904), `SPN Domain Agent City1` (:26335), `SPN Domain Agent City2` (:26336); `openan-demo` mockagent gateway (:9300) with the stub agents `service-assurance`, `fault-diagnosis`, `livestream`, `wireless-domain` and `energy-saving` |
| TLS | Self-signed sample-agent certificates; `AGENTS_VERIFY_TLS=false` |
| Evidence | JUnit XML and pytest logs per run under `~/.sit-run/reports/` on the host; per-case frame dumps under `e2e/evidence/system-integration/` on the host |

### 1.4 Execution Period and Personnel

| Item | Content |
| --- | --- |
| Execution period | 2026-12-03 ~ 2026-12-05 (first analysed run 2026-12-03; evidence runs 2026-12-05) |
| Executor | Junjie Huang |
| Test owner | Junjie Huang |

---

## 2. Case Execution Results

All numbers in this section come from the evidence runs on test package commit `90f68c9` against the component versions of §1.1: two Mock LLM runs and one real-LLM run. An `xfail` case counts as executed and as not passed.

### 2.1 Overall Data

| Metric | Value | Target | Met |
| --- | --- | --- | --- |
| Number of planned cases | 37 | - | - |
| Case execution rate | 100% (37/37: 34 Mock LLM cases, 3 real-LLM cases) | =100% | Yes |
| Case pass rate (overall) | 97.3% (36/37) | =100% (Framework §8.3) | No |
| P0 pass rate | 100% (12/12) | =100% | Yes |
| P1 pass rate | 94.7% (18/19) | =100% | No |
| P2 pass rate | 100% (6/6) | >=80% | Yes |
| Failed case archiving rate (issue + `skip-temporarily`) | 100% (1/1 open failure references an issue) | =100% | Yes |

The one case that did not pass is `SIT-spn-line-full-process-005`. It is marked `xfail(strict=True)` for an open component defect (§2.4, §3.2); the marker turns the case red again as an unexpected pass once the component is fixed.

### 2.2 Layered Results

| Layer | Executed | Passed | Pass rate | Notes |
| --- | --- | --- | --- | --- |
| FIT | - | - | - | Out of scope for this report |
| SIT | 37 | 36 | 97.3% | The five scenarios of §1.2; the 100% requirement is not met because of one open component defect |
| A2A-T protocol conformance | - | - | - | Out of scope; owned by the specialized protocol plan |
| Deployment modes (install/upgrade/rollback) | - | - | - | Out of scope; owned by the installation plan |

Per scenario:

| Scenario | Executed | Passed | Not passed |
| --- | --- | --- | --- |
| S1 SPN dedicated-line diagnosis | 9 | 9 | 0 |
| S2 SPN cross-city full process | 9 | 8 | 1 (`SIT-spn-line-full-process-005`, component defect) |
| S3 Cross-domain complaint | 8 | 8 | 0 |
| S4 Broadband complaint handling | 7 | 7 | 0 |
| RAN energy saving | 4 | 4 | 0 |

### 2.3 Automation and Execution Layer Statistics

| Metric | Value |
| --- | --- |
| Automation rate (P0/P1 require 100%) | 37/37 cases automated (31/31 for P0 and P1) |
| Number of smoke / full / slow cases | 12 / 22 / 3 |
| Number of cases marked `skip-temporarily` (each must reference an issue) | 0; 1 case is `xfail(strict=True)` and references the issue of §2.4 |

### 2.4 Failed Case List

| Case ID | Priority | Failure symptom | Related issue | Status | Evidence (trace/log/screenshot links) |
| --- | --- | --- | --- | --- | --- |
| [SIT-spn-line-full-process-005] | Not rated (to be assigned at the review) | One unreachable worker fails its step; the result of the parallel City1 step, which the worker completed, never reaches the center stream or the execution record | [integration-test#59](https://github.com/project-openan/integration-test/issues/59) | Fixed in orchestration-center #240; case re-enabled; rerun pending (see §9) | Host: `~/.sit-run/reports/20261205-215626-90f68c9/sit-mock-run-1.xml`, `sit-mock-run-2.xml`; frame dump `e2e/evidence/system-integration/test_unreachable_worker_fails_execution_and_prevents_aggregation/005-frames.json` |

---

## 3. Defect Statistics

### 3.1 Defect Overview

| Severity | New | Closed | Remaining | SLA compliance (Framework §9.1) |
| --- | --- | --- | --- | --- |
| P0 | 0 | 0 | 0 | No open P0 defect |
| P1 | 0 | 0 | 0 | - |
| P2 | 0 | 0 | 0 | - |
| P3 | 0 | 0 | 0 | - |
| Not yet rated | 1 | 0 | 1 | Severity to be assigned at the review |

The one defect is tracked as [integration-test#59](https://github.com/project-openan/integration-test/issues/59); its severity is left to the Integration Testing WG review.

### 3.2 Remaining Defects and Risks

| Issue | Severity | Impact | Workaround | Risk acceptor | Latest fix version |
| --- | --- | --- | --- | --- | --- |
| A failed parallel step hides the result of its sibling step: the engine reports a step failure with the execution-outcome event type `error`, the Host Agent maps it to a failed task state, and the center relays no later event of the run (§2.4) | Not yet rated | The execution outcome (`failed`) is correct; the stream and the execution record lack the result of the sibling step that finished later | None | To be decided at the review | To be decided |
| Real-LLM intent generation depends on the model: with `baidu/deepseek-v4.1-flash` the center rejected the generated PSOP in all three attempts with HTTP 422 (`Invalid catalog skill reference`); with `zhipu/glm-5.4` all three real-LLM cases passed | Observation, not a defect | A weaker model cannot be used for intent-driven generation in this release | Use `zhipu/glm-5.4`, or a model of equal capability, for intent-driven generation | To be decided at the review | - |
| The sample Host Agent holds complaint data only for the step names `diagnosis_city1` and `diagnosis_city2`; a PSOP generated with other step names fails at execution with `No SPN complaint data configured for step <name>` (`SIT-cross-domain-complaint-008` passes on structure only) | Observation, not a defect | Freely generated PSOPs do not execute end to end on the sample Host Agent | None for the sample; the case asserts structure only | To be decided at the review | - |

### 3.3 Defect Trend

- The three real-LLM cases all pass with `zhipu/glm-5.4`: with `baidu/deepseek-v4.1-flash`, `SIT-cross-domain-complaint-008` did not pass because the Orchestration Center rejected the generated PSOP (HTTP 422, invalid catalog skill reference); switching the model to `zhipu/glm-5.4` made all three cases pass.

---

## 4. Non-Functional Test Results

Not in scope for this SIT report. Performance, stress, capacity, 7x24h stability, reliability/fault injection, A2A-T protocol conformance, security and compatibility are owned by the specialized plans; the SIT scope here is functional closed-loop behavior only.

| Area | Result | Conclusion |
| --- | --- | --- |
| Performance | Not measured in this report | See the specialized test plan |
| Stress and capacity | Not measured in this report | See the specialized test plan |
| Long-duration stability | Not measured in this report | See the specialized test plan |
| Reliability and fault injection | Covered functionally by the exception cases of S1-S4, not by non-functional benchmarks: unreachable worker, unregistered worker, rejected and aborted negotiation, non-whitelisted policy, PSOP declared for another host, Intent without a match. All of them pass except `SIT-spn-line-full-process-005` (§2.4) | Case results in §2 |
| A2A-T protocol conformance | Not measured in this report | See the specialized protocol plan |
| Security | Not measured in this report | See the specialized test plan |
| Compatibility | Not measured in this report | See the specialized test plan |

---

## 5. Coverage and Requirement Traceability

| Metric | Value | Target | Met |
| --- | --- | --- | --- |
| Requirement coverage (approved requirements with corresponding executed cases) | 37/37 case rows link [integration-test#34](https://github.com/project-openan/integration-test/issues/34) and all 37 were executed | 100% | Yes |
| Integration test API coverage (counted by OpenAPI paths) | Not measured in this report | >=80% | - |
| Module UT line coverage | Out of scope | >=70% (core >=80%), no downward trend | - |

Scenario-to-case mapping is authoritative in [testcases-system-integration.csv](../../plans/26-winter/testcases-system-integration.csv); the per-case test-function mapping is in each specification.

---

## 6. Quality Metrics Summary (Release Decision Input)

| Metric | Value | Notes |
| --- | --- | --- |
| Case execution rate / pass rate (overall, P0, P1) | 100% / 97.3% overall, 100% P0, 94.7% P1 | Evidence runs on `90f68c9`; one case is an expected failure |
| Defect density | Not computed | One open defect; no code-size baseline for the components under test |
| Remaining defects (by severity) | 1, not yet rated | §3.2 |
| Automation rate | 100% (37/37 cases; 31/31 for P0 and P1) | Every row of the case table is automated |
| Flaky rate (inconsistency ratio on case reruns) | 0% for the 34 Mock LLM cases (two runs on the same commit with identical outcomes); not established for the 3 real-LLM cases beyond one run on the final commit | One real-LLM run on the final commit |
| Coverage | See Section 5 | Requirement coverage 100%; API coverage not measured |

---

## 7. Conclusions and Recommendations

- [ ] Meets FIT exit criteria (Framework §8.2) - not applicable to this SIT report
- [ ] Meets SIT exit / release entry criteria (Framework §8.3) - not met: the SIT pass rate is 97.3% with one case not passing, and the criteria require 100% without skips. The 7x24h stability run, the install, upgrade and rollback paths and the compatibility matrix are not evaluated by this report.
- [ ] Conditional pass (conditions and remaining items: close the defect of §2.4 or accept its risk and rerun `SIT-spn-line-full-process-005`; decide the model used for intent-driven generation; risk acceptor: to be decided at the review; latest closure version: to be decided)

**Conclusions and recommendations**:

1. 36 of the 37 planned cases pass on the component versions of §1.1, including all P0 cases and all three real-LLM cases with `zhipu/glm-5.4`.
2. The release does not meet the SIT exit criterion of a 100% pass rate. Recommend fixing the defect of §2.4 in the workflow engine SDK and the Host Agent, removing the `xfail` marker and rerunning the case before the release entry is granted.
3. If the defect is not fixed in time, the Integration Testing WG needs to rate it and to name a risk acceptor; the SIT result is then a conditional pass.
4. Use `zhipu/glm-5.4` (or a model of equal capability) for intent-driven generation; `baidu/deepseek-v4.1-flash` did not produce a valid PSOP in this environment.

---

## 8. Review Record

| Item | Content |
| --- | --- |
| Review date | Pending |
| Attendees | Integration Testing WG |
| Sign-off | |
| Review comments | |

---

## 9. Post-report Update

On 2026-12-17, [integration-test#59](https://github.com/project-openan/integration-test/issues/59) was confirmed fixed by [orchestration-center#240](https://github.com/project-openan/orchestration-center/pull/240) and closed. The `xfail(strict=True)` marker was removed from `SIT-spn-line-full-process-005` so the case runs as a normal P1 case again.

The run recorded in §2 still predates the fix. The case must be rerun against the fixed build and this report's §2.4, §3 and §7 conclusions updated before the SIT exit review.

---

## Appendix

- Evidence (on the test host `linux-openan-test-0002`, directory `~/.sit-run/reports/20261205-215626-90f68c9/`): `RUN.txt` (commit and component versions), `sit-mock-run-1.xml` and `.log`, `sit-mock-run-2.xml` and `.log`, `sit-real-run-1.xml` and `.log`. No Allure report and no CI pipeline were used for this run.
- Per-case frame dumps of the first analysed run: `e2e/evidence/system-integration/` on the test host.
- Test plan: [system-integration-test-plan.md](../../plans/26-winter/system-integration-test-plan.md)
- Case table: [testcases-system-integration.csv](../../plans/26-winter/testcases-system-integration.csv)
- Scenario inventory: [sit-scenarios.md](../../plans/26-winter/sit-scenarios.md)
- Component defects: [integration-test#59](https://github.com/project-openan/integration-test/issues/59)
- Framework: [OpenAN Integration Testing Process and Framework.md](../../OpenAN%20Integration%20Testing%20Process%20and%20Framework.md)
- Glossary: [glossary.md](../../glossary.md)
- Test Checklist: [openan-test-checklist.md](../../openan-test-checklist.md)
