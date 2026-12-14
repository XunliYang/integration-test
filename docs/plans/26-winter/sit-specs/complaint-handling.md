# SIT Specification S4: Home Broadband Complaint Handling

> *Version: v0.3 (Draft)*
> *Milestone: `26-winter` | Archive path: `docs/plans/26-winter/sit-specs/`*
> *Maintained by: OpenAN Integration Testing Working Group*
> *Language: English*
> *Scenario slug: `complaint-handling` - Case IDs: `[SIT-complaint-handling-<number>]`*
> *Scenario baseline: [sit-scenarios.md](../sit-scenarios.md) S4*
> *Governance baseline: [OpenAN Integration Testing Process and Framework](../../../OpenAN%20Integration%20Testing%20Process%20and%20Framework.md) (cited as "Framework" below)*
> *Terms: [glossary.md](../../../glossary.md)*

---

## 1. Scope

This specification defines the SIT requirements for scenario S4, derived from the multi-agent example case "Home Broadband Complaint Handling" (https://openan.dev/best-practices/usecase.html).

**In scope** - the five published steps as OpenAN realizes them:

1. **Intent capture**: a call-center-style complaint Intent is submitted to the Orchestration Center;
2. **Workflow recall**: the Orchestration Center selects the saved workflow matching the complaint category (`POST /api/v1/orchestrate/search`, intent-driven `POST /api/v1/orchestrate/execute`);
3. **Agent retrieval**: the Host Agent resolves the workers named by the workflow from the Registry Center at execution time;
4. **Multi-agent execution**: the Host Agent runs the branch workflow - one diagnosis step with one subtask per worker, then an aggregation step - over A2A-T;
5. **Closure or expert handoff**: after aggregation, conditional edges route either to autonomous closure or to the expert-handoff step, which receives the full upstream diagnostic context.

Realization note: OpenAN ships no agent named Customer Care, Billing, CDN or Vendor FAN and no NOC endpoint. The workers are openan-demo `mockagent` instances that answer the Task-T request from their stub data; the business names are labels on them. "Expert handoff" is the Host Agent's expert-handoff SelfLoop step fed with every upstream result; "no NOC endpoint" means the handoff is asserted as *the step that receives the context*, not as an outbound call.

**Out of scope**: mockagent's own behaviour (a test dependency, not an object under test); PSOP generation correctness (S3); negotiation outcomes (S2); UI.

**Variants** (one scenario - both branches share scope, realization and protocol set):

| Variant | Trigger Intent | Workers (label -> mockagent instance) | Route after aggregation |
| --- | --- | --- | --- |
| A - outage / billing | "No internet for two days" | Customer Care -> `service-assurance-stub`; Billing -> `fault-diagnosis-stub`; Vendor 1 FAN -> `wireless-domain-stub` | closure |
| B - streaming / speed | "YouTube/Netflix playback is slow" | Customer Care -> `service-assurance-stub`; CDN -> `livestream-stub`; Vendor 2 FAN -> `wireless-domain-stub` | closure |
| A' - unresolved edge case | an outage Intent the workflow cannot resolve | as A | expert handoff |

## 2. System Under Test

**Process overview:** One complaint (Intent) runs the loop end to end. The branch PSOP is either created directly by the test or generated from the Intent by the center; the center selects it - by Intent recall or by `psop_id` - and dispatches it to the sample Host Agent, which resolves the workers named by the workflow from the Registry Center and sends one `private-line-complaint` Task-T request per worker in parallel. Each mockagent worker answers from its stub data, the Host Agent aggregates the three artifacts in the `merge_analysis` SelfLoop, and the conditional edges route the execution to `autonomous_closure` or - for the unresolved variant - to `expert_handoff`, whose context holds every upstream result. The test reads the center's SSE frame sequence and the execution record, asserting the exact worker set, the routing decision and the artifact structure; teardown deletes the PSOP and clears Mock LLM rules.

### 2.1 Topology

```
test (pytest) -- POST /api/v1/orchestrate/intent|search|execute -->  Orchestration Center :5001 --> Mock LLM
   |                                                                        | dispatch
   |                                                                        v
   |                                              Host Agent :8904 (orchestration-center samples)
   |                                                   | Task-T private-line-complaint, one subtask per worker
   v                                                   v
Registry Center :5000 <-- register_mockagents.py -->  mockagent gateway :9300 (openan-demo, LLM-less)
                                                     /agents/service-assurance-stub/  /agents/fault-diagnosis-stub/
                                                     /agents/livestream-stub/         /agents/wireless-domain-stub/
```

### 2.2 Components and Realization

| Component | Role in S4 | Constraint |
| --- | --- | --- |
| `registry-center` | Cards of the Host Agent, the SPN samples and the mockagent instances (`provider.organization=OpenAN-Stub`, name `mockagent_<id>`) | mockagent cards are registered with `openan-demo/mockagent/tools/register_mockagents.py` (static cards, loopback URLs of the gateway) |
| `orchestration-center` backend (:5001) | PSOP storage, generation, recall, execution, records | as S1 |
| `orchestration-center/samples` Host Agent | Executes the branch workflow: generates the Task-T request for step `diagnosis_city2`, aggregates in `merge_analysis`, evaluates the conditional edges through `on_route` | `.env` -> Mock LLM; the Host Agent has complaint data only for the step names `diagnosis_city1` / `diagnosis_city2`, so the diagnosis step of both branches is `diagnosis_city2` |
| openan-demo `mockagent` (`gateway`, port 9300) | Workers: `service-assurance-stub`, `fault-diagnosis-stub`, `livestream-stub`, `wireless-domain-stub` | Started LLM-less (default); every instance answers `private-line-complaint` from its variants or the baseline pool with `COMPLETED`; HTTP only |
| `workflow-exec-engine`, `a2a-t-sdk` | inside the Host Agent | as S1 |
| Mock LLM | Host Agent SelfLoop and routing decisions; center generation and recall | as S1 |

Realization of the published steps:

| Published step | Realized by | LLM-dependent | Observable output |
| --- | --- | --- | --- |
| Intent capture | test -> center (`intent` / `execute` / `psop_id`) | no | HTTP status, SSE `start` frames |
| Workflow recall | `WorkflowRetrieval` | yes | `start`(`searching`) -> `start`(`loading`, `workflow_id`) |
| Agent retrieval | center `GET /rest/v1/orchestrate/agent-cards`; Host Agent loads worker cards from the registry at execution time | no | card list; a worker not registered -> `Agent not found` |
| Multi-agent execution | one `AllSuccess` step `diagnosis_city2` with one subtask per worker (all run in parallel), then `merge_analysis` SelfLoop on the Host Agent with `context_from=["diagnosis_city2"]` | yes | `task_request` per worker, `agent_response` per worker, `step_complete`, SelfLoop output |
| Closure or expert handoff | `merge_analysis.next` = two conditional edges: `{"step":"autonomous_closure","condition":"... route=allow ..."}` and `{"step":"expert_handoff","condition":"... route=deny ..."}` (or the reverse); the Host Agent's `on_route` asks the model, which answers `true` / `false`; both targets are Host Agent SelfLoop steps with `context_from=["*"]` | yes (routing) | `route_decision` frames (`allowed` true / false), `step_start` of exactly one target, its SelfLoop prompt containing every upstream output |

The `route=allow` / `route=deny` marker inside the condition text is the fixture's way of stating the expected routing; the Mock LLM's routing rule answers `true` only for conditions that carry `route=allow`. Workers answer from stub data: `service-assurance-stub` returns a prompt-type artifact (text) with a dataset match; the other instances return data-type artifacts (`faultManagement.TroubleTicket`); the engine reads `text`, so the aggregation context contains the `service-assurance-stub` text.

## 3. Environment and Configuration Contract

| Variable | Usage in S4 |
| --- | --- |
| `REGISTRY_CENTER_URL`, `REGISTRY_ACCESS_TOKEN`, `REGISTRY_VERIFY_TLS` | Card discovery (`GET /rest/v1/registry-center/agent-cards?organization=OpenAN-Stub`) |
| `ORCHESTRATION_CENTER_URL`, `ORCH_ACCESS_PASSWORD` | Bearer token, PSOPs, execution, records, `GET /rest/v1/orchestrate/agent-cards` |
| `MOCK_LLM_URL`, `SIT_LLM_MODE`, `AGENTS_VERIFY_TLS`, `EVIDENCE_DIR` | as S1 |
| `MOCKAGENT_GATEWAY_URL` | Base URL of the mockagent gateway (`http://127.0.0.1:9300`); used only by the readiness check (`GET /health` lists the instances) - the workflow never calls the gateway from the test |

## 4. Test Data and Fixtures

| Fixture | Scope | Content | Cleanup |
| --- | --- | --- | --- |
| Branch PSOPs | function | Branch A / B / A' PSOPs created through `POST /rest/v1/orchestrate/workflows` with unique names: `diagnosis_city2` (subtasks per worker, skill `stub-responder`), `merge_analysis` (Host Agent, `result-aggregation`), `autonomous_closure` and `expert_handoff` (Host Agent, `result-aggregation`, `context_from=["*"]`), terminal `next` | deleted |
| Intents | function | Branch A, B and A' Intent strings with a unique per-run marker | none |
| Mock LLM rules | function | Generation: Intent marker -> branch PSOP template with the marker's worker set and routing markers (tokens resolved from the catalog); Retrieval: Intent marker -> `[<branch PSOP name>]`; Routing: built-in `route=allow` rule | cleared |
| mockagent cards | environment (read-only baseline) + function | The four worker cards are registered by the environment bring-up and the instances run in the gateway; the test additionally registers `mockagent_unreachable-stub` (closed port) for the fault case | the test-owned card is deregistered (registry detail GET returns an empty `agentCards` list) |

## 5. Case Matrix

| Case ID | Name | Variant | Priority | Status | Execution |
| --- | --- | --- | --- | --- | --- |
| `[SIT-complaint-handling-001]` | Branch A (outage/billing) closes autonomously with exactly its three workers | A | P0 | Ready | smoke |
| `[SIT-complaint-handling-002]` | Branch B (streaming/speed) closes autonomously with exactly its three workers | B | P0 | Ready | smoke |
| `[SIT-complaint-handling-003]` | Intent is generated into the branch workflow, recalled by Intent and executed by the intent-driven entry | A + B | P0 | Ready | smoke |
| `[SIT-complaint-handling-004]` | Unresolved complaint routes to expert handoff carrying every upstream result | A' | P1 | Ready | full |
| `[SIT-complaint-handling-005]` | Registered but unreachable worker fails the execution | fault | P1 | Ready | full |
| `[SIT-complaint-handling-006]` | Worker not registered fails before any request is sent | fault | P1 | Ready | full |
| `[SIT-complaint-handling-007]` | Concurrent complaints of both branches stay isolated | A + B concurrent | P2 | Ready | full |

Requirement Link for P0/P1: https://github.com/project-openan/integration-test/issues/34; `Automatable=Yes` for all rows. S4 runs with the Mock LLM only.

### 5.1 Case definitions (preconditions / steps / assertions / cleanup)

Common preconditions: registry, center, Host Agent and SPN samples, mockagent gateway with `service-assurance-stub`, `fault-diagnosis-stub`, `livestream-stub`, `wireless-domain-stub` running, Mock LLM; `SIT_LLM_MODE=mock`; Bearer token.

**001 - Branch A end to end (P0)**
- Preconditions: branch A PSOP created with `route=allow` on the closure edge.
- Steps: (1) `GET /rest/v1/orchestrate/agent-cards`; (2) `GET /rest/v1/orchestrate/execute?psop_id=<A>`; read the stream; (3) read the three `task_request` frames and the `agent_response` frames; (4) read the `route_decision` frames and the `step_start` frames after `merge_analysis`; (5) read the record.
- Assertions: (1) the list contains the three worker cards with skill `stub-responder`; (2) the stream ends with `complete`, no `error`; (3) the `task_request` frames name exactly `mockagent_service-assurance-stub`, `mockagent_fault-diagnosis-stub`, `mockagent_wireless-domain-stub` (no other agent, no duplicate) and every `agent_response` carries one artifact; the `service-assurance-stub` artifact has a text part and `metadata.openan.datasetMatch`; (4) `route_decision` for `autonomous_closure` has `allowed=true`, for `expert_handoff` `allowed=false`; `step_start` appears for `autonomous_closure` and never for `expert_handoff`; (5) the record `status=success` with five successful steps.
- Cleanup: delete the PSOP.

**002 - Branch B end to end (P0)**
- Preconditions: branch B PSOP with `route=allow` on the closure edge.
- Steps and assertions: as 001, with the worker set `mockagent_service-assurance-stub`, `mockagent_livestream-stub`, `mockagent_wireless-domain-stub`.
- Cleanup: delete the PSOP.

**003 - Generate, recall, execute by Intent (P0)**
- Preconditions: generation rules for Intent A -> branch A PSOP template, Intent B -> branch B template; retrieval rules A -> `[<A name>]`, B -> `[<B name>]`.
- Steps: (1) `POST /api/v1/orchestrate/intent` for A and for B; (2) `POST /api/v1/orchestrate/search` for A and for B; (3) `POST /api/v1/orchestrate/execute {"task": "<A>"}` and `{"task": "<B>"}`; read both streams; (4) read both records.
- Assertions: (1) two `201` responses whose tasks reference only `mockagent_*` cards and `Host Agent`, with the worker sets of the two branches and the routing markers on the closure / handoff edges; (2) search for A returns A first and never B, search for B returns B first and never A; (3) each stream shows `searching` -> `loading` with its own `workflow_id` -> `dispatching` -> `complete`, and each `task_request` set equals its branch's workers; (4) both records `success`.
- Cleanup: delete both PSOPs; clear rules.

**004 - Expert handoff with full context (P1)**
- Preconditions: branch A' PSOP with `route=allow` on the `expert_handoff` edge and `route=deny` on the closure edge.
- Steps: (1) execute by `psop_id`; read the stream; (2) read the `route_decision` and `step_start` frames after `merge_analysis`; (3) `GET /_control/requests` and read the SelfLoop prompt the Host Agent sent for `expert_handoff`; (4) read the record's `step_outputs`.
- Assertions: (1) the stream ends with `complete`; (2) `route_decision` for `expert_handoff` `allowed=true`, for `autonomous_closure` `allowed=false`; `step_start` appears for `expert_handoff` and never for `autonomous_closure`; (3) the SelfLoop prompt's execution context lists `diagnosis_city2` and `merge_analysis` with the three worker outputs (the `service-assurance-stub` text and the two data artifacts) - the full diagnostic context is handed over; (4) `step_outputs` has keys for `diagnosis_city2`, `merge_analysis` and `expert_handoff`, and no `autonomous_closure` key.
- Cleanup: delete the PSOP; clear captures.

**005 - Unreachable worker (P1)**
- Preconditions: the test registers card `mockagent_unreachable-stub` (a copy of the `service-assurance-stub` card under a new name whose URL points at a closed loopback port); PSOP as branch A with `mockagent_fault-diagnosis-stub` replaced by `mockagent_unreachable-stub`.
- Steps: execute; read the three `task_response` frames, the frames after them and the record.
- Assertions: the `service-assurance-stub` and `wireless-domain-stub` `task_response` statuses are `success`; the `mockagent_unreachable-stub` `task_response` status is `failed` with a transport-family `error_code`; `merge_analysis` never starts; the stream ends with `error`; the record `status=failed`.
- Cleanup: delete the PSOP; deregister the card.

**006 - Worker not registered (P1)**
- Preconditions: PSOP as branch A with `mockagent_fault-diagnosis-stub` replaced by `mockagent_not-registered`.
- Steps and assertions: as 005, except the failing `task_response` carries the `Agent not found` error and no agent response.
- Cleanup: delete the PSOP.

**007 - Concurrent complaints stay isolated (P2)**
- Preconditions: branch A and B PSOPs.
- Steps: start both executions concurrently; read both streams and records.
- Assertions: both end with `complete`; each stream's `task_request` set is its own branch's; no task id or agent response appears in both streams; two records, each `success` with its own `psop_id`.
- Cleanup: delete both PSOPs.

## 6. Assertion and Evidence Rules

As S1 §6. Worker artifacts are asserted by presence, type (text vs data part) and dataset-match metadata, never by stub wording; the handoff context (004) is asserted on the Mock LLM's captured request because the Host Agent exposes the SelfLoop input nowhere else.

## 7. Tags, Naming, and Code Layout

Test file `e2e/system-integration/test_complaint_handling.py`; shared clients in `e2e/system-integration/utils/`; tags as S1 §7; `components` includes `mockagent` on every row.

## 8. Execution, CI Mapping, and Gates

| Trigger | S4 subset |
| --- | --- |
| Daily build | smoke: 001-003 |
| RC / pre-release | full: 001-007 |

Serial execution only (Mock LLM rules; the started / stopped `fault-diagnosis-stub` instance).

## 9. Open Items

None.
