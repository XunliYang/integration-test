# SIT Specification S1: SPN Dedicated-Line Complaint, Single City

> *Version: v0.3 (Draft)*
> *Milestone: `26-winter` | Archive path: `docs/plans/26-winter/sit-specs/`*
> *Maintained by: OpenAN Integration Testing Working Group*
> *Language: English*
> *Scenario slug: `spn-line-diagnosis` - Case IDs: `[SIT-spn-line-diagnosis-<number>]`*
> *Scenario baseline: [sit-scenarios.md](../sit-scenarios.md) S1*
> *Governance baseline: [OpenAN Integration Testing Process and Framework](../../../OpenAN%20Integration%20Testing%20Process%20and%20Framework.md) (cited as "Framework" below)*
> *Terms: [glossary.md](../../../glossary.md)*

---

## 1. Scope

This specification defines the SIT requirements for scenario S1, derived from "China Mobile Guangdong: A2A-T Cross-City SPN Dedicated-Line Complaint Handling", Phase 1 (https://openan.dev/best-practices/guangdong-mobile-a2at-usecase.html): the single-city dedicated-line complaint diagnosis that validated the protocol's basic capabilities and both integration approaches.

**In scope** - the single-city diagnosis closed loop as OpenAN realizes it:

1. An Intent (the complaint) reaches the Host Agent either through **Orchestration-driven execution** (the Orchestration Center loads the PSOP and dispatches it) or through **direct invocation** (the caller sends the A2A-T request to the Host Agent);
2. The Host Agent executes a one-step diagnosis workflow: it generates the Task-T request and sends it to the SPN Domain Agent worker named in the PSOP;
3. When the Task-T request lacks a required slot, the worker raises a Negotiation-T proposal and the Host Agent answers it (this is the sample's implemented negotiation, see §2.2);
4. The worker returns the diagnosis; the Host Agent reports the execution result and terminal state.

The published case's "expert confirms the diagnosis" is the test's assertion on the returned result; the published OMC and process-center systems have no OpenAN component and are out of scope.

**Variants** of this one scenario (see sit-scenarios.md §2):

| Variant | Execution entry | Step | Negotiation |
| --- | --- | --- | --- |
| A - orchestration-driven, complete request | Orchestration Center | `diagnosis_city2` (both Task-T slots present) | none |
| B - orchestration-driven, missing slot | Orchestration Center | `diagnosis_city1` (`任务对象` deliberately blank) | PROPOSE -> ACCEPT |
| C - direct invocation | Host Agent A2A endpoint | A or B | as A / B |

**Out of scope** (do not duplicate here):

- Single-API contract checks (workflow CRUD, sandbox verification, login) -> FIT cases in `e2e/orchestration-center/` and `e2e/registry-center/`;
- The two-city parallel workflow and the Authorization-T / Notification-T lifecycle -> S2 (`spn-line-full-process`);
- On-the-fly PSOP generation -> S3 (`cross-domain-complaint`);
- Performance, stability, UI -> specialized plans.

## 2. System Under Test

**Process overview:** One dedicated-line diagnostic Intent runs the loop end to end. The test either asks the Orchestration Center to execute a saved one-step PSOP (Orchestration-driven execution) or posts the A2A-T request straight to the Host Agent (direct invocation). In both entries the Host Agent generates the `private-line-complaint` Task-T request for the step's SPN worker and sends it; `diagnosis_city1` leaves `任务对象` blank, so the worker raises a Negotiation-T PROPOSE and the Host Agent answers ACCEPT, while `diagnosis_city2` carries both slots and does not negotiate. The worker returns the diagnosis artifact, and the Host Agent reports the terminal state plus, for the orchestration entry, the execution record. The test asserts the frame order, the negotiated slot value, the worker identity, the terminal state and the absence of a center record on the direct path; teardown deletes the PSOP, deregisters test-owned cards and clears Mock LLM rules.

### 2.1 Topology

```
test (pytest)                                        Mock LLM (test-owned, OpenAI-compatible)
   |  A. GET /rest/v1/orchestrate/execute?psop_id=      ^  ^  ^
   |  C. POST <Host Agent>/message:stream               |  |  |
   v                                                    |  |  |
Orchestration Center :5001  ---- dispatch (A2A-T) -->  Host Agent :8904   (orchestration-center samples)
   |  reads PSOP, loads AgentCards                       |  Task-T / Negotiation-T
   v                                                    v
Registry Center :5000 <---- cards ----          SPN Domain Agent City1 :26335 /a2a/json
   ^                                            SPN Domain Agent City2 :26336 /a2a/json
   |  registration (start_agents_server)
   +---------------------------------------------------/
```

### 2.2 Components and Realization

| Component | Role in S1 | Constraint |
| --- | --- | --- |
| `registry-center` (HTTPS :5000) | AgentCard registration and discovery for the Host Agent and the two workers | Started by the environment; `REGISTRY_ACCESS_TOKEN` for the test client |
| `orchestration-center` backend (:5001) | PSOP storage, Orchestration-driven execution, SSE relay, execution records | `persistence_mode=file`, `deployment_mode=single`, `agent_registry_url` -> registry; its `models.yaml` chat model points at the Mock LLM |
| `orchestration-center/samples` | `Host Agent` (`https://127.0.0.1:8904`), `SPN Domain Agent City1` (:26335), `SPN Domain Agent City2` (:26336), started with `python -m samples.start_agents_server` | `.env` with `A2AT_LLM_BASE_URL` -> Mock LLM and `HOST_ORCHESTRATION_*` credentials; self-signed TLS (`AGENTS_VERIFY_TLS=false`) |
| `workflow-exec-engine` (inside the Host Agent) | Executes the PSOP, drives the Negotiation-T loop (`max_negotiation_exchanges=3`) | `>=0.1.2,<0.2` |
| `a2a-t-sdk` (inside Host Agent and workers) | Task-T content generation and validation, Negotiation-T proposal / accept-reject / abort content | `>=1.2.0,<2` |
| Mock LLM | Answers every LLM call of the components with scripted responses; exposes a control API to the test | Test-owned: `e2e/system-integration/utils/mock_llm/` |

Realization of the business steps:

| Published step | Realized by | LLM-dependent | Observable output |
| --- | --- | --- | --- |
| Complaint reaches the workbench | A: `GET /rest/v1/orchestrate/execute?psop_id=`; C: `POST /message:stream` on the Host Agent | no | SSE frames; A2A task status updates carrying `__sdk_event__` |
| Workbench asks the SPN domain agent to diagnose | Host Agent `SpnControlPoint.on_task` generates the Task-T `private-line-complaint` request for step `diagnosis_city1` / `diagnosis_city2` and the engine sends it | yes (slot extraction) | `task_request`, `agent_request` events |
| Information is missing -> negotiation | Worker validates the Task-T request; a missing required slot raises a Negotiation-T `INPUT_REQUIRED` proposal; the Host Agent answers ACCEPT / REJECT / ABORT | yes (content and negotiation validation) | `negotiation_request`, `negotiation_resolved` / `negotiation_failed` events |
| Diagnosis returned | Worker business step returns the diagnosis text as the Task-T artifact | yes (free text; fixed by the Mock LLM) | `agent_response`, `task_response`, `complete` events with `step_outputs` |
| Expert confirms | Test asserts the result | no | Execution record `status=success` |

Known sample behaviour the cases rely on: step `diagnosis_city1` always negotiates because the Host Agent blanks its `任务对象` slot; step `diagnosis_city2` carries both slots and does not negotiate; the Host Agent has complaint data only for these two step names.

## 3. Environment and Configuration Contract

All variables exist in `e2e/.env.template`; no hardcoded addresses or credentials.

| Variable | Usage in S1 |
| --- | --- |
| `REGISTRY_CENTER_URL`, `REGISTRY_ACCESS_TOKEN`, `REGISTRY_VERIFY_TLS` | Discover the Host Agent and worker cards (names, URLs, skills) |
| `ORCHESTRATION_CENTER_URL`, `ORCH_ACCESS_PASSWORD` | Login (`POST /rest/v1/orchestrate/auth/login`), Bearer token (`POST /api/v1/auth/token`), PSOP CRUD, execution, records |
| `MOCK_LLM_URL` | Mock LLM base URL; tests use its `/_control/*` API to install and clear per-case response rules |
| `SIT_LLM_MODE` | `mock` (default) or `real`; selects which cases run (§5) |
| `AGENTS_VERIFY_TLS` | `false` for the self-signed certificates of the sample agents |
| `EVIDENCE_DIR` | Failure evidence |

Rules (Framework §6.6): no new variable may be introduced by S1 code without updating `e2e/.env.template` and the README in the same change.

## 4. Test Data and Fixtures

| Fixture | Scope | Content | Cleanup |
| --- | --- | --- | --- |
| Sample AgentCards | environment (read-only baseline) | `Host Agent` (org `Huawei`), `SPN Domain Agent City1`, `SPN Domain Agent City2`, registered by `samples.start_agents_server` | Not test-owned; never mutated |
| Single-city PSOPs | function | One `AllSuccess` step named `diagnosis_city2` (variant A) or `diagnosis_city1` (variant B) with one subtask for the matching worker and `next=[{"step":"end","condition":""}]`; created through `POST /rest/v1/orchestrate/workflows` with a unique name | `DELETE /rest/v1/orchestrate/workflows/{id}` (re-query returns 404) |
| Declared-host PSOP | function | Variant A PSOP plus `"workflow_host": "Transport Workbench Agent"` (a host that is not registered) | deleted |
| Unreachable-worker card | function | Card `SPN Domain Agent City9` (skill `SPN-private-line-service-complain-diagnosis`) whose URL points at a closed loopback port | deregistered |
| Mock LLM rules | function | Response rules installed through `PUT /_control/overrides` (default rules already cover every S1 call; a case adds rules only to force an outcome) | `DELETE /_control/overrides` |
| Login session | session (read-only) | Orchestration Center Bearer token | not shared mutable state |

Default Mock LLM behaviour for S1 calls: slot extraction echoes the input data; content validation reports exactly the slots whose value is blank as `content.param_missing`; negotiation validation returns the items listed in the proposal; the Host Agent's SelfLoop and the worker's diagnosis prompts receive fixed report strings. Assertions never depend on the wording of those strings except where the string is the fixture itself.

## 5. Case Matrix

| Case ID | Name | Variant | Priority | Status | Execution |
| --- | --- | --- | --- | --- | --- |
| `[SIT-spn-line-diagnosis-001]` | Orchestration-driven single-city diagnosis completes without negotiation | A | P0 | Ready | smoke |
| `[SIT-spn-line-diagnosis-002]` | Orchestration-driven diagnosis completes after one accepted negotiation | B | P0 | Ready | smoke |
| `[SIT-spn-line-diagnosis-003]` | Direct invocation of the Host Agent completes without a center execution record | C (A) | P0 | Ready | smoke |
| `[SIT-spn-line-diagnosis-004]` | Direct invocation and orchestration-driven execution reach the same worker and outcome | A + C | P1 | Ready | full |
| `[SIT-spn-line-diagnosis-005]` | PSOP declared for another host is rejected by both entry points | declared host | P1 | Ready | full |
| `[SIT-spn-line-diagnosis-006]` | Registered but unreachable worker fails the execution with a transport error | fault | P1 | Ready | full |
| `[SIT-spn-line-diagnosis-007]` | Worker not registered in the registry fails before any request is sent | fault | P1 | Ready | full |
| `[SIT-spn-line-diagnosis-008]` | Raw-intent dispatch lets the Host Agent recall the workflow itself | recall on host | P1 | Ready | full |
| `[SIT-spn-line-diagnosis-009]` | Real LLM: orchestration-driven diagnosis completes (structure only) | A, `llm=real` | P2 | Ready | slow |

P0/P1 rows use Requirement Link https://github.com/project-openan/integration-test/issues/34 and `Automatable=Yes`.

### 5.1 Case definitions (preconditions / steps / assertions / cleanup)

Common precondition for every case: the registry, the Orchestration Center, the three sample agents and the Mock LLM are up; `SIT_LLM_MODE=mock` (except 009); the test holds a center Bearer token. The event names below are the `type` values of the SSE frames (`data: {"type","data","timestamp"}`) for Orchestration-driven execution and of the `__sdk_event__` metadata on the Host Agent's task status updates for direct invocation.

**001 - Orchestration-driven, no negotiation (P0)**
- Preconditions: variant A PSOP created; default Mock LLM rules.
- Steps: (1) `GET /rest/v1/orchestrate/execute?psop_id=<id>` with the Bearer token and read the SSE stream to its end; (2) list the frame types in order; (3) read the `task_request` and `agent_response` frames; (4) `GET /rest/v1/orchestrate/execution-records` and select the record whose `psop_id` equals the test PSOP; (5) read that record's `execution_history` and `events`.
- Assertions: (1) the stream starts with `start`(`phase=loading`), `psop_update`, `start`(`phase=dispatching`, `target_agent=Host Agent`) and ends with `complete` then `close`; (2) no `negotiation_*` frame and no `error` frame appears; (3) exactly one `task_request` names `SPN Domain Agent City2` and the `agent_response` carries one received message with a Task-T artifact; (4) exactly one record exists for the PSOP with `status=success` and `error=null`; (5) `execution_history` holds one entry for `diagnosis_city2` with `status=success` and its task status `success`; the record's `events` contains the same `complete` frame.
- Cleanup: delete the PSOP; assert 404 on re-query.

**002 - Orchestration-driven, accepted negotiation (P0)**
- Preconditions: variant B PSOP created; default rules.
- Steps: (1) execute as in 001 and read the stream; (2) read the `negotiation_request` and `negotiation_resolved` frames; (3) read the `task_response` frame for the step; (4) read the execution record.
- Assertions: (1) the stream ends with `complete`; (2) exactly one `negotiation_request` names `SPN Domain Agent City1` with `exchange=1` and its request carries `negotiationContext.performative=PROPOSE` and `templateUri=Negotiation-T/information-negotiation/propose/v1`; one `negotiation_resolved` follows it and its reply performative is `ACCEPT` with an item for `任务对象` whose value is the City1 port from the Host Agent's complaint data; (3) the `task_response` status is `success`; (4) the record `status=success`.
- Cleanup: delete the PSOP.

**003 - Direct invocation (P0)**
- Preconditions: variant A PSOP created; the Host Agent card discovered from the registry (`supportedInterfaces[0].url`); the record count for the PSOP is 0.
- Steps: (1) `POST <Host Agent>/message:stream` with a message whose metadata carries `__orch_psop_id__=<id>` and the intent text; consume the stream to the final task state; (2) list the `__sdk_event__` types in order; (3) `GET /rest/v1/orchestrate/execution-records` and filter by `psop_id`.
- Assertions: (1) the final task state is `COMPLETED` and the last events are `complete`, `close`; the SDK `start` event carries an `execution_id` (UUID); (2) `step_start`, `task_request` (`SPN Domain Agent City2`), `agent_request`, `agent_response`, `step_complete` appear in that order; (3) no execution record exists for the PSOP: the center did not drive the execution.
- Cleanup: delete the PSOP.

**004 - Both entry points agree (P1)**
- Preconditions: variant B PSOP created.
- Steps: (1) orchestration-driven execution; read `negotiation_resolved`, `task_response` and `complete`; (2) direct invocation of the same PSOP; read the same frames; (3) compare.
- Assertions: (1) and (2) both end with `complete`; (3) both name the same worker, both carry exactly one accepted negotiation for `任务对象`, and both `task_response` artifacts carry the same Task-T metadata text (the Mock LLM's fixed diagnosis string, i.e. the fixture echoed).
- Cleanup: delete the PSOP.

**005 - Declared for another host (P1)**
- Preconditions: declared-host PSOP created.
- Steps: (1) `GET /rest/v1/orchestrate/execute?psop_id=<id>`; read the stream; (2) direct invocation with `__orch_psop_id__=<id>`; read the final task state and the `error` event; (3) read the execution record for the PSOP.
- Assertions: (1) after `start`(`phase=loading`) and `psop_update` the stream ends with one `error` frame whose `data.code=HOST_AGENT_NOT_FOUND` and no SDK event follows; no `start`(`phase=dispatching`) frame appears, because the center resolves the declared host before it announces or starts a dispatch (`exec_engine.py` `OrchestrationEngine.events`: "Resolution failures yield one structured `error` event and never reach transport"); (2) the task ends `FAILED` and the `error` event text states the PSOP is declared for `Transport Workbench Agent` while the host is `Host Agent`; no `task_request` appears; (3) the record `status=failed` with that error text.
- Cleanup: delete the PSOP.

**006 - Unreachable worker (P1)**
- Preconditions: register card `SPN Domain Agent City9` with a closed loopback port; variant A PSOP whose subtask agent is `SPN Domain Agent City9`.
- Steps: (1) orchestration-driven execution; read the stream; (2) read the `task_response` frame and the record.
- Assertions: (1) the stream ends with `error`, never `complete`; (2) the `task_response` status is `failed` with an `error_code` in the transport family (`a2a.*` or `workflow.timeout`) and the record `status=failed`.
- Cleanup: delete the PSOP, deregister the card (registry detail GET returns an empty `agentCards` list).

**007 - Worker not registered (P1)**
- Preconditions: variant A PSOP whose subtask agent is `SPN Domain Agent City8` (never registered).
- Steps and assertions: as 006, except the `error` text identifies the missing agent (`Agent not found`) and the `task_response` carries no agent response.
- Cleanup: delete the PSOP.

**008 - Recall on the Host Agent (P1)**
- Preconditions: variant A PSOP created with a distinctive name; Mock LLM rule: a retrieval request whose intent contains the case's intent marker returns `[<PSOP name>]`.
- Steps: (1) `GET /rest/v1/orchestrate/dispatch?intent=<marker>&agent_name=Host Agent`; read the stream; (2) `GET /_control/requests` and find the retrieval request the Host Agent sent to `POST /api/v1/orchestrate/search`; (3) read the record for the PSOP.
- Assertions: (1) the first frame is `start` with `phase=dispatching` (no `searching` / `loading` phase) and the stream ends with `complete`; (2) the Host Agent issued exactly one search for the marker before the first `task_request`; (3) the record `status=success`.
- Cleanup: delete the PSOP; clear Mock LLM rules and captured requests.

**009 - Real LLM (P2, `llm=real`)**
- Preconditions: `SIT_LLM_MODE=real` (skips otherwise); the environment's LLM configuration points at a real OpenAI-compatible API; variant A PSOP.
- Steps: orchestration-driven execution; read the stream and the record.
- Assertions: the stream ends with `complete`, exactly one `task_request` names the City2 worker, the artifact carries a non-empty Task-T metadata text, and the record `status=success`. No wording is asserted.
- Cleanup: delete the PSOP.

## 6. Assertion and Evidence Rules

- Assertions land on: HTTP status and envelope (`code`, `status`, `data`), SSE frame `type` sequences and `data` fields, A2A task states and `__sdk_event__` metadata, execution-record fields, registry card fields, Mock LLM control-API captures;
- Mock LLM strings are asserted only when the string is the fixture echoed back (004); no free text generated from a real model is ever asserted;
- No `sleep`: SSE streams are consumed to their terminal frame, records are read with a bounded poll (the record is persisted after the stream closes), Mock LLM state through its control API;
- On failure preserve the frame list, the execution record, the Mock LLM captured requests and the sample agents' logs in `EVIDENCE_DIR`;
- Every case deletes its PSOP, deregisters test-owned cards and clears Mock LLM rules and captures in teardown.

## 7. Tags, Naming, and Code Layout

- Test file: `e2e/system-integration/test_spn_line_diagnosis.py`; functions `test_<action>_<expected_result>`;
- Shared clients: `e2e/system-integration/utils/` (center, registry, A2A, Mock LLM);
- Tags (Framework §6.4): `feature=system-integration`, `environment=online`, `components` from each CSV row's Component Deps, `priority`, `execution` per §5, `milestone=26-winter`, Case ID, `llm=real` on 009.

## 8. Execution, CI Mapping, and Gates

| Trigger | S1 subset |
| --- | --- |
| Daily build | smoke: 001-003 |
| RC / pre-release | full: 001-008; slow: 009 when a real LLM is configured |

SIT exit (Framework §8.3): all S1 cases that run under the environment's `SIT_LLM_MODE` pass; cases skipped because of the LLM mode are reported as "not selected", not as skips in the gate.

## 9. Open Items

None. Every assertion is backed by code paths present in the 2026-12-01 `main` branches of the components listed in §2.2.
