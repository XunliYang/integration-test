# OpenAN System Integration Test Plan

> Version: v0.3 | Date: 2026-12-01 | Author: Junjie Huang | Review status: Pending review
> Related feature proposal: [integration-test#34](https://github.com/project-openan/integration-test/issues/34) | Version milestone: `26-winter`
> Archive path: `docs/plans/26-winter/`
> Terms: [glossary.md](../../glossary.md)

---

## 1. Overview

### 1.1 Purpose

This plan defines the release-level System Integration Testing (SIT) scope for the OpenAN `26-winter` release. It verifies five business scenarios extracted from the published OpenAN use cases on the components that actually realize them: Registry Center, Orchestration Center (backend, sample Host Agent and SPN workers), the workflow execution engine, the A2A-T SDKs, openan-demo `mockagent` instances as workers, and a test-owned Mock LLM that makes every LLM-dependent step deterministic.

The scenario inventory is in [sit-scenarios.md](sit-scenarios.md). The five scenario specifications linked below are the design source for the 37 rows in [testcases-system-integration.csv](testcases-system-integration.csv). A sixth scenario (cross-domain fault handling, CMCC Fujian) is registered without code because no OpenAN component realizes it.

### 1.2 Scope

**In scope**:

- Realization of each published closed loop on OpenAN components: Intent entry (Orchestration-driven execution and direct invocation), PSOP generation and recall, Host Agent execution, worker collaboration over Task-T, Negotiation-T outcomes, the Authorization-T / Notification-T lifecycle of the sample agents, conditional routing to closure or expert handoff;
- Deterministic assertions on real outputs: HTTP envelopes, SSE frame sequences, A2A task states and artifacts, execution records, registry cards, Mock LLM captures;
- Exception paths that the components define: worker unreachable or unregistered, PSOP declared for another host, no matching workflow, invalid generated PSOP, negotiation rejected / aborted / exhausted;
- Three non-gating real-LLM variant cases with structure-only assertions.

**Out of scope**:

- Single-module behavior owned by component UT or FIT (`e2e/orchestration-center/`, `e2e/registry-center/`, `e2e/openan-installation/`);
- A2A-T protocol conformance and cross-language SDK interop owned by the specialized protocol plan;
- Business systems of the published cases without an OpenAN component: call centers, process centers, element management systems, network elements, operator deployment tiers;
- openan-demo's own behavior (a test dependency, not an object under test);
- Pure UI layout and styling;
- Performance, capacity, 7x24h stability, security and compatibility benchmarks owned by their specialized plans.

### 1.3 References

| Document | Link/Path |
|------|----------|
| SIT tracking issue | [integration-test#34](https://github.com/project-openan/integration-test/issues/34) |
| OpenAN Integration Testing Process and Framework | `docs/OpenAN Integration Testing Process and Framework.md` |
| SIT scenario inventory | `docs/plans/26-winter/sit-scenarios.md` |
| S1 specification | `docs/plans/26-winter/sit-specs/spn-line-diagnosis.md` |
| S2 specification | `docs/plans/26-winter/sit-specs/spn-line-full-process.md` |
| S3 specification | `docs/plans/26-winter/sit-specs/cross-domain-complaint.md` |
| S4 specification | `docs/plans/26-winter/sit-specs/complaint-handling.md` |
| S5 specification | `docs/plans/26-winter/sit-specs/intent-energy-saving.md` |
| Case-table field rules | `docs/templates/testcases-template-fields.md` |
| Best-practice sources | https://openan.dev/best-practices.html |
| Glossary | `docs/glossary.md` |

## 2. Objects Under Test

| Component | Repository / package | Version/Build | Test Layer | Realized capability under test |
|------|------|----------|----------|------|
| Registry Center | `registry-center` | Environment build (`agent_registry`, :5000) | SIT | AgentCard registration and discovery; cards of the Host Agent, the SPN workers and the mockagent workers |
| Orchestration Center backend | `orchestration-center` (`orchestrate/`, :5001) | Environment build; `persistence_mode=file`, `deployment_mode=single` | SIT | PSOP storage, intent-to-PSOP generation (`/api/v1/orchestrate/intent`), workflow recall (`/api/v1/orchestrate/search`, `/retrieve-*`), Orchestration-driven execution (`/rest/v1/orchestrate/execute`, `/dispatch`, `/api/v1/orchestrate/execute`), SSE relay, execution records, template import, AgentCard proxy |
| Orchestration Center sample agents | `orchestration-center/samples` (`python -m samples.start_agents_server`) | Same checkout | SIT | `Host Agent` (:8904): Task-T generation, SelfLoop aggregation, conditional routing, Negotiation-T answers, Authorization-T / Notification-T lifecycle; `SPN Domain Agent City1` / `City2` (:26335 / :26336): Task-T validation, Negotiation-T proposals, policy whitelist, recovery-result push |
| Workflow execution engine | `workflow-exec-engine` | `>=0.1.2,<0.2` (inside the Host Agent) | SIT dependency | DAG scheduling, remote task wait, Negotiation-T loop (`max_negotiation_exchanges=3`), event contract |
| A2A-T SDK | `a2a-t-sdk-python` | `>=1.2.0,<2` (inside the Host Agent, the workers, the mockagent instances and the test client) | SIT dependency | Task-T / Negotiation-T / Authorization-T / Notification-T content generation and validation |
| mockagent workers | `openan-demo/mockagent` (gateway :9300) | Environment checkout | SIT dependency | Workers for S4 (`service-assurance-stub`, `fault-diagnosis-stub`, `livestream-stub`, `wireless-domain-stub`) and S5 (`energy-saving-stub`); not an object under test |
| Mock LLM | `e2e/system-integration/utils/mock_llm/` | Test package | Test infrastructure | OpenAI-compatible scripted responses for every LLM call of the components; control API for per-case rules and request captures |

Only components participating in a case are declared in that row's `Component Deps`. The Mock LLM is test infrastructure and never appears in `Component Deps`.

## 3. Test Strategy

### 3.1 Test Layers

| Layer | Executor | Scope |
|------|--------|------|
| FIT | Feature WG | Feature-level integration correctness and module contracts |
| SIT | Integration Testing WG | The five cross-component business scenarios in this plan |

### 3.2 Test Types

- [x] Functional testing: frame sequences, task states, identifiers, structured results, records;
- [x] Exception testing: unreachable or unregistered workers, declared host mismatch, no matching workflow, invalid generated PSOP;
- [x] Protocol testing: Negotiation-T outcomes (accept / reject / abort / ACCEPT failing worker-side validation), Authorization-T policy delivery and whitelist, Notification-T subscription and recovery-result push;
- [ ] Performance, stress, stability, security, compatibility, deployment benchmarking: covered by specialized plans.

### 3.3 Test Method

- Execute on an environment-provided stack: the developer or CI starts the Registry Center, the Orchestration Center with its sample agents, the mockagent gateway and the Mock LLM as described in `e2e/system-integration/README.md`; the test package starts no product component;
- Use the Mock LLM for every gating case: all LLM consumers (the center's `models.yaml`, the A2A-T SDK `.env` of the samples, the mockagent instance of S5) point at it; per-case outcomes are forced through its control API and cleared in teardown;
- Real-LLM runs are variant cases (`llm=real`, `execution=slow`) selected by `SIT_LLM_MODE=real`; they assert identifiers, structure, status and state, never generated wording;
- Use bounded waits only: SSE streams are consumed to their terminal frame, records are polled after the stream closes, Notification-T pushes are read with an explicit bound, the Mock LLM is queried through its control API; never `sleep`;
- Isolate mutable fixtures per case (test-owned PSOPs and cards, Mock LLM rules, worker policy) and restore all test-controlled state in teardown;
- Preserve frame lists, execution records, Mock LLM captures and agent logs in `EVIDENCE_DIR` on failure.

### 3.4 Automation Strategy

- Every row has `Automatable=Yes`, `status:ready` and a test-function mapping in its specification; no row is blocked by an open contract;
- Case rows use `System Test` (the cross-component closed-loop type); the generator's `System Test` support (skills/e2e-test-code-gen) lands them in one package with one file per scenario;
- `SIT_LLM_MODE` selects the executable set: `mock` runs the 34 Mock LLM cases and skips the 3 `llm=real` cases with an explicit reason; `real` runs the 3 `llm=real` cases and skips the Mock LLM cases. Skips caused by the LLM mode are reported as "not selected" and are not gate skips;
- Serial execution only: Mock LLM rules and captures are process-wide and S2-007 mutates a worker policy.

## 4. Test Scenarios

| Scenario ID | Scenario Description | Components | Case Count | Priority Distribution | Realization | Specification |
|---------|---------|----------|------------|-----------------------|---------------|---------------|
| S1 | SPN dedicated-line complaint, single city: orchestration-driven execution and direct invocation, with and without negotiation | orchestration-center; registry-center; workflow-exec-engine; a2a-t-sdk | 9 | P0 3 / P1 5 / P2 1 | Complete on the sample Host Agent and SPN workers | [S1](sit-specs/spn-line-diagnosis.md) |
| S2 | SPN dedicated-line complaint, cross-city full process: parallel diagnosis, aggregation, negotiation outcomes, Authorization-T / Notification-T lifecycle | orchestration-center; registry-center; workflow-exec-engine; a2a-t-sdk | 9 | P0 2 / P1 5 / P2 2 | Complete for diagnosis, aggregation and the sample lifecycle; OMC restoration and performance verification have no component | [S2](sit-specs/spn-line-full-process.md) |
| S3 | Cross-domain collaborative complaint handling without a pre-coded workflow: generation, recall, intent-driven execution | orchestration-center; registry-center; workflow-exec-engine; a2a-t-sdk | 8 | P0 2 / P1 4 / P2 2 | Complete through the center's generator and retrieval | [S3](sit-specs/cross-domain-complaint.md) |
| S4 | Home broadband complaint handling: branch workflows, three workers per branch, closure or expert handoff | orchestration-center; registry-center; workflow-exec-engine; a2a-t-sdk; mockagent | 7 | P0 3 / P1 3 / P2 1 | Complete with mockagent instances as workers | [S4](sit-specs/complaint-handling.md) |
| S5 | Intent-driven RAN energy saving: Task-T request, validation and Negotiation-T with the RAN worker | registry-center; a2a-t-sdk; mockagent | 4 | P0 2 / P1 2 / P2 0 | Partial: Task-T and Negotiation-T only; execution and evaluation have no component | [S5](sit-specs/intent-energy-saving.md) |
| S6 | Cross-domain fault handling (P&E + wireless) | - | 0 | - | None (AN L4 cards only, no executor) | registered in [sit-scenarios.md](sit-scenarios.md) §3 |

The case-level `Status` and `Execution` columns in each specification are authoritative for execution selection; the CSV carries the same state as `status:ready` and `execution_strategy` in Notes.

## 5. Test Case Design

### 5.1 Numbering Rules

- Case IDs follow `[SIT-<scenario>-<number>]` with the scenario slug as the `<scenario>` segment and are globally unique;
- Each scenario numbers its own cases from `001`; a variant of an existing scenario stays in that scenario instead of inventing a new slug;
- S4 continues the existing `[SIT-complaint-handling-001]` slug from `docs/templates/testcases-template.csv`; the S-number order of the inventory does not affect case IDs;
- SIT automation follows Framework §6.2: one directory `e2e/system-integration/` with one file per scenario `test_<scenario>.py`, functions `test_<action>_<expected_result>`, shared clients in `utils/`;
- This plan contains 37 case rows: S1 9, S2 9, S3 8, S4 7, S5 4 (P0 12 / P1 19 / P2 6); 3 of them are real-LLM variant cases.

### 5.2 Priority Definitions

| Priority | Definition | Pass Requirement |
|--------|------|---------------------------|
| P0 | Core closed-loop path | 100% |
| P1 | Major functionality and defined degradation | 100% |
| P2 | General variants and non-gating real-LLM variants | At least 80% for intermediate execution; final SIT exit follows Framework §8.3 |

Cases not selected by the environment's `SIT_LLM_MODE` are outside every denominator.

### 5.3 Label Dimensions

Every automated case carries `feature=system-integration`, `environment=online`, case-derived `components`, `priority`, `execution=smoke|full|slow`, `milestone=26-winter`, the Case ID, and `llm=real` on the three real-LLM variants.

### 5.4 Case Table

The 16-column case table is archived at `docs/plans/26-winter/testcases-system-integration.csv`. Its header is verbatim from the repository template; no status column is added. Readiness and orchestration metadata are carried in Notes as semicolon-separated `key:value` entries (`status`, `design_method`, `language_profile`, `protocol_primitive`, `environment`, `execution_strategy`, `automation_mapping`, `llm`).

Every P0/P1 row links to [integration-test#34](https://github.com/project-openan/integration-test/issues/34) as the SIT scenario epic.

### 5.5 Case Design Requirements

- Every case has independent preconditions, numbered steps, deterministic assertions, cleanup/recovery, and a test-function mapping;
- Each numbered step holds one action; each `see result N` maps to exactly one assertion;
- No case relies on "same as" another case; different fault modes are separate cases;
- Parallel behavior uses structural assertions (both `step_start` before both `step_complete`), never timing;
- Each case is independently runnable and leaves no orphaned PSOP, execution, card, Mock LLM rule or worker policy.

## 6. Test Environment and Data

### 6.1 Environment Topology

| Item | Value |
|----|------|
| Deployment mode | Environment-provided local stack: Registry Center, Orchestration Center (`python -m orchestrate.start`), sample agents (`python -m samples.start_agents_server`), mockagent gateway, Mock LLM |
| Environment provider | Developer workstation or CI host, following `e2e/system-integration/README.md` |
| Build under test | Component checkouts or images identified by the environment; `workflow-exec-engine>=0.1.2,<0.2`, `a2a-t-sdk>=1.2.0,<2` |
| Network path | Real HTTP/HTTPS and A2A calls between test, center, Host Agent, workers and Mock LLM; no in-process substitution |
| Evidence | JUnit XML plus frame lists, records, Mock LLM captures and agent logs archived per run |

### 6.2 Dependent Services

| Dependency | Configuration | Notes |
|------|------|------|
| Mock LLM | `MOCK_LLM_URL` | Started before the components; the center's `models.yaml`, the samples' `.env` (`A2AT_LLM_BASE_URL`) and the S5 mockagent instance point at it |
| LLM mode | `SIT_LLM_MODE=mock` (default) / `real` | Selects the executable set (§3.4) |
| Registry identity | `REGISTRY_ACCESS_TOKEN`, `REGISTRY_VERIFY_TLS` | Secrets stay outside the repository |
| Center identity | `ORCH_ACCESS_PASSWORD` | File-mode `admin` account; the test mints its own Bearer token |
| Sample agents | `AGENTS_VERIFY_TLS=false` | Self-signed certificates generated by `generate_selfsign_cert`; URLs are read from the registry cards |
| mockagent gateway | `MOCKAGENT_GATEWAY_URL` | Cards registered with `tools/register_mockagents.py`; the S5 instance uses the test package's agents directory through `MOCK_AGENT_AGENTS_DIR` |
| Real LLM (variant cases only) | Component LLM configuration of the environment | `SIT_LLM_MODE=real`; never configured from the test package |

### 6.3 Test Data

- Test-owned PSOPs per case (single-city, two-city, branch, declared-host and fault variants) and generated PSOPs from marker Intents;
- Marker Intents and Mock LLM rule tables (generation, retrieval, negotiation outcome, routing);
- Test-owned registry cards for unreachable workers;
- Authorization-T / Notification-T requests built with the a2a-t SDK from the sample lifecycle's data;
- Energy-saving Task-T data with the `ran-energy-saving` slots.

### 6.4 Environment Variables

`e2e/.env.template` carries the SIT contract: `REGISTRY_CENTER_URL`, `REGISTRY_ACCESS_TOKEN`, `REGISTRY_VERIFY_TLS`, `ORCHESTRATION_CENTER_URL`, `ORCH_ACCESS_PASSWORD`, `MOCK_LLM_URL`, `SIT_LLM_MODE`, `AGENTS_VERIFY_TLS`, `MOCKAGENT_GATEWAY_URL`, `EVIDENCE_DIR`. SIT consumes no other variable: `USE_MOCK_LLM` names a switch no component implements, and the execution-observation and dispatch variables in the template belong to the component FIT plans. A variable that a future automation PR consumes must be added to the template and the README in the same change.

## 7. Entry and Exit Criteria

| Gate | Criteria | Source |
|------|----------|--------|
| Design entry | Scenario inventory, specification, CSV row, requirement link and readiness state are aligned | This plan |
| Automation entry for a case | `status:ready` (all rows) | This plan §3.4 |
| Smoke / full execution | Select by `execution` label under the environment's `SIT_LLM_MODE` | Framework §7.2 and this plan |
| Ready-case gate | Selected P0/P1 pass rate 100%; no missing assertions or unmanaged mutable state | Framework §8.3 |
| Final SIT exit / release entry | Framework §8.3 requirements pass; every selected case executed; S6 remains registered without code | Framework §8.3 |

## 8. Defect Management

- Failed executed cases open issues with Case ID, build, environment, frame list, execution record, Mock LLM captures and fixture state attached;
- Severity and response follow Framework §9.1;
- A fix adds or updates a regression case and reruns the affected scenario;
- A failure caused by the Mock LLM, the environment bring-up or mockagent is triaged as test infrastructure or dependency, not as a product defect.

## 9. Schedule and Responsibilities

| Milestone | Date / Window | Owner | Deliverable |
|------|--------|--------|--------|
| Test plan and case-table review | Before RC execution | Integration Testing WG | Reviewed plan and 16-column CSV |
| Mock LLM and environment bring-up | Before first automated run | Integration Testing WG | `e2e/system-integration/README.md`, Mock LLM, clients |
| 26-winter SIT execution window (RC-1) | 2026-12-01 through 2026-12-16, per #34 | Integration Testing WG | Selected-case results and exit conclusion |
| SIT report | After RC-1 execution | Integration Testing WG | `docs/reports/26-winter/` report and exit conclusion |

Development ownership in the CSV is assigned to the participating OpenAN Component WGs; test design and execution ownership is the Integration Testing WG.

## 10. Risks and Mitigations

| Risk | Impact | Mitigation |
|------|--------|------------|
| Real LLM instability | Flaky variant cases | Variant cases are non-gating and assert structure only; gating cases use the Mock LLM |
| Sample agents change their fixture behaviour (step names, blanked slot, whitelist) | Assertions on sample-specific behaviour fail | The specifications cite the behaviour; a change updates the specification and the case together |
| Mock LLM rule leakage between cases | Wrong outcome in a later case | Rules are replaced and cleared through the control API in every setup and teardown; serial execution |
| Fault injection leaves mutated state | Subsequent cases fail | Test-owned cards and PSOPs only; `finally` restoration of the worker policy; post-teardown assertions |
| mockagent cards advertise loopback URLs | Cross-host runs dial the wrong address | Single-host bring-up; cross-host needs `--public-url-base` and re-registration (README known limitations) |
| Incorrect component labels | Wrong environment provisioning | Derive labels from each CSV row's Component Deps |

## 11. Deliverables and Archive

| Deliverable | Archive Path |
|--------|---------|
| Scenario inventory | `docs/plans/26-winter/sit-scenarios.md` |
| Scenario specifications | `docs/plans/26-winter/sit-specs/` |
| Test plan | `docs/plans/26-winter/system-integration-test-plan.md` |
| Case table | `docs/plans/26-winter/testcases-system-integration.csv` |
| Automated test code and Mock LLM | `e2e/system-integration/` (automation PR) |
| Test report | `docs/reports/26-winter/` (execution/report PR) |
| Glossary | `docs/glossary.md` |

## 12. Revision History

| Version | Date | Change |
| --- | --- | --- |
| v0.3 | 2026-12-01 | Rewrite on real component capabilities: six scenarios extracted from the four published use cases (S6 registered without code); 37 rows, all Ready; Mock LLM replaces the non-existent `USE_MOCK_LLM` switch; openan-demo mockagent as test dependency; sample agents as the SPN realization; three real-LLM variant cases; SIT variables reduced to the contract in §6.4 |
| v0.2 | 2026-12-01 | 26-winter SIT refresh (superseded: based on contracts without a component realization) |
| v0.1 | 2026-11-25 | Initial SIT plan |

## Appendix

- Test Checklist: `docs/openan-test-checklist.md`
- Framework: `docs/OpenAN Integration Testing Process and Framework.md`
- Tracking issue: https://github.com/project-openan/integration-test/issues/34
