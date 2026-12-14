# SIT Specification S2: SPN Dedicated-Line Complaint, Cross-City Full Process

> *Version: v0.3 (Draft)*
> *Milestone: `26-winter` | Archive path: `docs/plans/26-winter/sit-specs/`*
> *Maintained by: OpenAN Integration Testing Working Group*
> *Language: English*
> *Scenario slug: `spn-line-full-process` - Case IDs: `[SIT-spn-line-full-process-<number>]`*
> *Scenario baseline: [sit-scenarios.md](../sit-scenarios.md) S2*
> *Governance baseline: [OpenAN Integration Testing Process and Framework](../../../OpenAN%20Integration%20Testing%20Process%20and%20Framework.md) (cited as "Framework" below)*
> *Terms: [glossary.md](../../../glossary.md)*

---

## 1. Scope

This specification defines the SIT requirements for scenario S2, derived from "China Mobile Guangdong: A2A-T Cross-City SPN Dedicated-Line Complaint Handling", Phase 2: the full complaint process - parallel diagnosis by two city OMCs, aggregation, and the advanced protocol capabilities Negotiation-T, Authorization-T and Notification-T.

**In scope** - what OpenAN realizes of the Phase 2 design:

1. The Orchestration Center composes the workflow from its bundled template: *generate the diagnosis request -> diagnose in parallel with two SPN domain agents -> summarize the diagnosis*;
2. The Host Agent executes it: both SPN Domain Agent workers run in parallel; City1 negotiates its missing slot; the Host Agent aggregates both results in a SelfLoop step;
3. Negotiation-T reaches every outcome the sample code defines (accept, reject, abort, and an ACCEPT that fails the worker's validation) through the implemented Host Agent / worker code;
4. Authorization-T and Notification-T as the sample implements them: the worker accepts an Authorization-T policy, opens a Notification-T subscription and pushes the recovery result of a diagnosis to its subscribers.

**Out of scope**: the OMC system, performance verification and the process-center write-back of the published design (no OpenAN component); single-city diagnosis (S1); PSOP generation (S3); FIT-level template and sandbox checks.

**Variants** (one scenario):

| Variant | What differs | Expected outcome |
| --- | --- | --- |
| happy path | template as bundled | both cities diagnosed, aggregated, `complete` |
| negotiation rejected | Host Agent answers the proposal with REJECT | City1 task failed, execution `failed` |
| negotiation aborted | Host Agent cannot validate the proposal and sends ABORT | City1 task failed with `negotiation.aborted` |
| unresolved accept | Host Agent answers ACCEPT but the worker's validation cannot resolve the requested field | City1 task failed, execution `failed` |
| one worker unreachable | City2 replaced by an unreachable worker | City1 succeeds, execution `failed`, no aggregation |
| authorized recovery | whitelist policy present on City1 | recovery result reports authorized / successful |
| unauthorized recovery | policy outside the whitelist | recovery result reports not authorized / failed |

## 2. System Under Test

**Process overview:** One cross-city complaint Intent runs the loop end to end. The test imports the bundled `spn_cross_city_diagnosis` template into a saved two-city PSOP and executes it through the Orchestration Center, which dispatches it to the Host Agent. The Host Agent starts `diagnosis_city1` and `diagnosis_city2` as independent root steps in parallel; City1 negotiates its blanked `任务对象` and the Host Agent answers ACCEPT, while City2 answers directly. Both results feed the `merge_analysis` SelfLoop, which starts only after both branches complete. At Host Agent start the `SpnExtensionLifecycle` has already delivered the Authorization-T policy to each worker and opened a `service-recovery` Notification-T subscription, so a City1 diagnosis pushes a `recovery-result` artifact carrying the ten published fields and the authorization verdict. The test asserts structural parallelism (both `step_start` before both `step_complete`, aggregation after both), the negotiation outcome, the terminal record and the notification payload; teardown deletes the PSOP, restores any mutated policy and closes the test subscription.

### 2.1 Topology

```
test (pytest)  -- A2A-T (Authorization-T / Notification-T) -->  SPN Domain Agent City1 :26335/a2a/json
   |                                                                | recovery-result artifact (Notification-T)
   | GET /rest/v1/orchestrate/execute?psop_id=                      v
   v                                                        Host Agent :8904  -- SpnExtensionLifecycle -->
Orchestration Center :5001  -- dispatch -->  Host Agent :8904  -- Task-T / Negotiation-T -->
   |                                                                    +--> SPN Domain Agent City2 :26336/a2a/json
   v
Registry Center :5000            Mock LLM (test-owned)
```

### 2.2 Components and Realization

Same components and constraints as S1 §2.2 (`registry-center`, `orchestration-center` backend and `samples`, `workflow-exec-engine`, `a2a-t-sdk`, Mock LLM). The PSOP under test is the bundled template `samples/workflow_templates/spn_cross_city_diagnosis.json`, imported through the center's template endpoint and saved with a test-owned ID:

```
diagnosis_city1 (AllSuccess, SPN Domain Agent City1) --+
                                                        +--> merge_analysis (SelfLoop, Host Agent, context_from both) --> end
diagnosis_city2 (AllSuccess, SPN Domain Agent City2) --+
```

Realization of the published Phase 2 steps:

| Published step | Realized by | LLM-dependent | Observable output |
| --- | --- | --- | --- |
| Center composes the workflow | `GET /rest/v1/orchestrate/templates`, `POST /rest/v1/orchestrate/templates/{id}/import` (returns the PSOP, not persisted), `POST /rest/v1/orchestrate/workflows` | no | workflow ID |
| Two OMCs diagnose in parallel | Two root steps without dependency; the engine starts both | yes (Task-T generation) | both `step_start` frames precede both `step_complete` frames |
| Workbench authorizes (Negotiation-T) | City1 worker raises PROPOSE; Host Agent `on_negotiation` answers ACCEPT / REJECT / ABORT | yes (validation) | `negotiation_request`, `negotiation_resolved`, `negotiation_failed` |
| Workbench summarizes | `merge_analysis` SelfLoop: `on_self_task` receives both upstream results | yes (free text) | `step_outputs.merge_analysis` |
| Workbench delivers the authorization policy (Authorization-T) | `SpnExtensionLifecycle` sends an Authorization-T `authorization-policy-management` request to each worker at Host Agent start; the worker validates and stores it | yes (validation) | worker task `COMPLETED`; later recovery result carries `是否已授权OMC自动抢通` |
| OMC notifies the workbench (Notification-T) | lifecycle opens a `service-recovery` subscription per worker; after a City1 diagnosis the worker pushes a `recovery-result` artifact to every subscriber | yes (validation) | artifacts `notification-subscription`, `recovery-result` with the ten fields of the published notification |
| OMC restores, workbench verifies performance, reports recovery | no OpenAN component; the sample's "recovery" is the fixed recovery sentence of the City1 worker | - | out of scope |

Sample behaviours the cases rely on: City1 always negotiates (`任务对象` blanked by the Host Agent) and always pushes a recovery result after its diagnosis; City2 never pushes; the lifecycle loop retries every 2 s until each worker accepted the policy and the subscription.

## 3. Environment and Configuration Contract

Identical to S1 §3 (`REGISTRY_CENTER_URL`, `REGISTRY_ACCESS_TOKEN`, `REGISTRY_VERIFY_TLS`, `ORCHESTRATION_CENTER_URL`, `ORCH_ACCESS_PASSWORD`, `MOCK_LLM_URL`, `SIT_LLM_MODE`, `AGENTS_VERIFY_TLS`, `EVIDENCE_DIR`).

## 4. Test Data and Fixtures

| Fixture | Scope | Content | Cleanup |
| --- | --- | --- | --- |
| Bundled template | environment (read-only) | `spn_cross_city_diagnosis` in `samples/workflow_templates/` | none |
| Two-city PSOP | function | The imported template saved under a unique name; the City2 agent replaced by `SPN Domain Agent City9` in the unreachable variant | deleted |
| Unreachable-worker card | function | As S1 | deregistered |
| Mock LLM rules | function | Default rules realize the happy path; rules for the variants: unknown requested item (-> REJECT), invalid negotiation-validation body (-> ABORT), ACCEPT validation without the requested field (-> worker-side failure) | cleared |
| Test-owned Authorization-T / Notification-T requests | function | Built with the a2a-t SDK from the same data the lifecycle uses (`generate_auth_prompt_from_data_with_schema`, `generate_notification_prompt_from_data_with_schema`) | none |
| Worker policy state | function | Case 007 overwrites City1's stored policy with a non-whitelisted one | the whitelist policy is re-sent in teardown and the worker answers `COMPLETED` |

## 5. Case Matrix

| Case ID | Name | Variant | Priority | Status | Execution |
| --- | --- | --- | --- | --- | --- |
| `[SIT-spn-line-full-process-001]` | Parallel two-city diagnosis with accepted negotiation aggregates into one result | happy path | P0 | Ready | smoke |
| `[SIT-spn-line-full-process-002]` | Rejected negotiation fails the City1 task and the execution without affecting City2 | rejected | P1 | Ready | full |
| `[SIT-spn-line-full-process-003]` | Aborted negotiation fails the City1 task with `negotiation.aborted` | aborted | P1 | Ready | full |
| `[SIT-spn-line-full-process-004]` | ACCEPT that leaves the requested field unresolved fails on the worker | unresolved accept | P1 | Ready | full |
| `[SIT-spn-line-full-process-005]` | One unreachable worker fails the execution and prevents aggregation | unreachable | P1 | Ready | full |
| `[SIT-spn-line-full-process-006]` | Authorized City1 diagnosis pushes a successful recovery result to Notification-T subscribers | authorized | P0 | Ready | smoke |
| `[SIT-spn-line-full-process-007]` | Policy outside the authorization whitelist yields a failed, unauthorized recovery result | unauthorized | P1 | Ready | full |
| `[SIT-spn-line-full-process-008]` | Bundled template imports to the published three-step workflow without being persisted | template | P2 | Ready | full |
| `[SIT-spn-line-full-process-009]` | Real LLM: parallel diagnosis and aggregation complete (structure only) | happy path, `llm=real` | P2 | Ready | slow |

Requirement Link for P0/P1: https://github.com/project-openan/integration-test/issues/34; `Automatable=Yes` for all rows.

### 5.1 Case definitions (preconditions / steps / assertions / cleanup)

Common preconditions as in S1. "Frames" are SSE frame types for Orchestration-driven execution.

**001 - Parallel diagnosis and aggregation (P0)**
- Preconditions: two-city PSOP saved; default Mock LLM rules.
- Steps: (1) `GET /rest/v1/orchestrate/execute?psop_id=<id>`; read the stream; (2) order the `step_start` and `step_complete` frames of the two diagnosis steps; (3) read the City1 `negotiation_*` frames and both `task_response` frames; (4) read the `merge_analysis` `task_request`, the SelfLoop `task_response` and the `complete` frame; (5) read the execution record.
- Assertions: (1) the stream ends with `complete` then `close` and no `error` frame; (2) both `step_start` frames (`diagnosis_city1`, `diagnosis_city2`) precede both `step_complete` frames; (3) City1 has exactly one `negotiation_request` followed by one `negotiation_resolved` with reply `ACCEPT`; City2 has none; both `task_response` statuses are `success`; (4) `merge_analysis` names `Host Agent` in its `task_request` frame (the `task_request` frames carry `step`, `subtask_index`, `agent` and `status` but no skill; the saved PSOP names skill `result-aggregation` for the step) and is requested only after both `step_complete` frames; its `task_response` status is `success`; (5) the record `status=success`, `execution_history` lists the three steps with `status=success`, and the `complete` frame's `step_outputs` has keys for all three steps.
- Cleanup: delete the PSOP.

**002 - Rejected negotiation (P1)**
- Preconditions: two-city PSOP; rule: the negotiation-validation answer lists a requested item that is not in the Host Agent's complaint data (name `非配置字段`).
- Steps: execute; read the City1 `negotiation_*` and `task_response` frames, the City2 `task_response`, the terminal frames and the record.
- Assertions: the City1 `negotiation_resolved` reply performative is `REJECT`; the City1 `task_response` status is `failed`; the City2 `task_response` status is `success`; no `task_request` for `merge_analysis` appears; the stream ends with `error`; the record `status=failed`.
- Cleanup: delete the PSOP; clear rules.

**003 - Aborted negotiation (P1)**
- Preconditions: two-city PSOP; rule: the negotiation-validation answer is an invalid body (three attempts fail).
- Steps and assertions: as 002, except the `negotiation_resolved` reply performative is `ABORT` and the City1 `task_response` `error_code` is `negotiation.aborted`.
- Cleanup: delete the PSOP; clear rules.

**004 - ACCEPT that leaves the requested field unresolved fails on the worker (P1)**
- Preconditions: two-city PSOP; rule: the negotiation-validation answer for the ACCEPT message returns `params` without `????`.
- Steps: execute; read the City1 `negotiation_*` frames, the City1 `task_response`, the terminal frames and the record.
- Assertions: the City1 `negotiation_resolved` reply performative is ACCEPT; the City1 `task_response` status is `failed` and carries no diagnosis artifact; the City2 `task_response` status is `success`; no `task_request` for `merge_analysis` appears; the stream ends with `error`; the record `status=failed`.
- Cleanup: delete the PSOP; clear rules.

Note: the sample worker never proposes twice (after ACCEPT it validates and runs its business step), so the engine's exchange budget cannot be exhausted on this path; the round-limit outcome is covered with the mockagent worker in S5-004.

**005 - One worker unreachable (P1)**
- Preconditions: `SPN Domain Agent City9` card registered with a closed port; two-city PSOP whose City2 subtask agent is City9.
- Steps: execute; read both `task_response` frames, the frames after them and the record.
- Assertions: the City1 `task_response` status is `success` (with its accepted negotiation); the City9 `task_response` status is `failed` with a transport-family `error_code`; `merge_analysis` never starts; the stream ends with `error`; the record `status=failed`.
- Cleanup: delete the PSOP; deregister the card.
- Status: the assertion on the City1 `task_response` is blocked by an open component defect; the test is `xfail(strict=True)` until it is fixed.

**006 - Authorized recovery result pushed over Notification-T (P0)**
- Preconditions: the Host Agent lifecycle has delivered the whitelist policy and opened its subscription (Host Agent up); the test opens its own `service-recovery` subscription on City1 (`POST /a2a/json/message:stream`) and reads the `notification-subscription` artifact; a single-city City1 PSOP (S1 variant B) exists.
- Steps: (1) orchestration-driven execution of the City1 PSOP; (2) read the artifacts pushed on the test subscription until one named `recovery-result` arrives (bounded wait); (3) read the artifact's data and metadata; (4) read the execution record.
- Assertions: (1) the execution ends `complete`; (2) exactly one `recovery-result` artifact follows the subscription artifact; (3) its data holds exactly the ten fields of the published recovery notification (`业务抢通方案执行状态`, `投诉诊断任务流水号`, `OSS侧事件流水号`, `接入端口名称`, `是否已授权OMC自动抢通`, `业务抢通方案名称`, `业务抢通方案详情`, `业务抢通方案执行结束时间`, `业务抢通方案执行结果`, `业务抢通方案执行失败原因`), with `是否已授权OMC自动抢通=是`, `业务抢通方案执行结果=成功`, `接入端口名称` equal to the City1 port, and `投诉诊断任务流水号` equal to the A2A task id of the diagnosis on the City1 worker (the `task_id` of its `agent_status_update` frames, where the workflow-level task id is `logical_task_id`; the sample worker reports `context.task_id`, see `samples/agents/spn_domain_agent.py` `_self_trigger_recovery`); the artifact metadata carries the Notification-T template URI `Notification-T/network-layer/service-recovery/v1`; (4) the record `status=success`.
- Cleanup: close the subscription; delete the PSOP.

**007 - Policy outside the whitelist (P1)**
- Preconditions: the test sends its own Authorization-T request to City1 whose policy operation is not in the worker's whitelist (`操作名称：路由调整`) and reads the `COMPLETED` reply; subscription open; single-city City1 PSOP.
- Steps: as 006.
- Assertions: the `recovery-result` data has `是否已授权OMC自动抢通=否`, `业务抢通方案执行结果=失败`, and a non-empty `业务抢通方案执行失败原因` stating the operation is outside the whitelist; all other field keys present.
- Cleanup: re-send the whitelist Authorization-T request and assert the worker answers `COMPLETED`; close the subscription; delete the PSOP.

**008 - Template import (P2)**
- Preconditions: none beyond the common ones.
- Steps: (1) `GET /rest/v1/orchestrate/templates`; (2) `POST /rest/v1/orchestrate/templates/spn_cross_city_diagnosis/import`; (3) `GET /rest/v1/orchestrate/workflows/{returned id}`.
- Assertions: (1) the list contains the SPN template with `step_count=3`; (2) the returned PSOP has steps `diagnosis_city1`, `diagnosis_city2`, `merge_analysis`, the agents and skills above, `merge_analysis.context_from` equal to both diagnosis steps and terminal `next`; the envelope `message` states the template was loaded for editing; (3) the PSOP is not persisted: 404. (This pins the realization step "center composes the workflow" before the execution cases copy it.)
- Cleanup: none.

**009 - Real LLM (P2, `llm=real`)**
- Preconditions: `SIT_LLM_MODE=real`; two-city PSOP.
- Steps and assertions: as 001 for frame order, participants and record status; the SelfLoop output is asserted non-empty, never by wording.
- Cleanup: delete the PSOP.

## 6. Assertion and Evidence Rules

As S1 §6, plus: parallelism is asserted structurally (both `step_start` before both `step_complete`, aggregation requested after both), never by timing; Notification-T pushes are read from the test's own subscription with a bounded wait; the worker policy mutated by 007 is restored in teardown and the restore is asserted.

## 7. Tags, Naming, and Code Layout

Test file `e2e/system-integration/test_spn_line_full_process.py`; shared clients in `e2e/system-integration/utils/`; tags as S1 §7 with `llm=real` on 009.

## 8. Execution, CI Mapping, and Gates

| Trigger | S2 subset |
| --- | --- |
| Daily build | smoke: 001, 006 |
| RC / pre-release | full: 001-008; slow: 009 when a real LLM is configured |

Serial execution only: 002-004 and 007 change Mock LLM rules or worker policy that other cases read.

## 9. Open Items

None.
