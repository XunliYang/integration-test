# SIT Specification S5: Intent-Driven RAN Energy Saving

> *Version: v0.3 (Draft)*
> *Milestone: `26-winter` | Archive path: `docs/plans/26-winter/sit-specs/`*
> *Maintained by: OpenAN Integration Testing Working Group*
> *Language: English*
> *Scenario slug: `intent-energy-saving` - Case IDs: `[SIT-intent-energy-saving-<number>]`*
> *Scenario baseline: [sit-scenarios.md](../sit-scenarios.md) S5*
> *Governance baseline: [OpenAN Integration Testing Process and Framework](../../../OpenAN%20Integration%20Testing%20Process%20and%20Framework.md) (cited as "Framework" below)*
> *Terms: [glossary.md](../../../glossary.md)*

---

## 1. Scope

This specification defines the SIT requirements for scenario S5, derived from "China Mobile Henan", Practice 2 (https://openan.dev/best-practices/henan-mobile-openan-usecase.html): intent-driven dynamic energy saving. **Only the part of the published closed loop that has an OpenAN component is specified.**

**In scope**:

1. **Intent as a Task-T request**: an energy-saving Intent is expressed with the a2a-t-sdk template `Task-T/network-layer/ran-energy-saving/v1` (zh-CN slot names `操作类型`, `任务描述`, `任务对象`, `任务目标`, `任务上下文`, `预期输出`; the first three required);
2. **Validation and Negotiation-T with the RAN worker**: the RAN worker validates the Task-T request; a missing slot raises an information-negotiation proposal; the client answers ACCEPT / REJECT / keeps proposing until the rounds are exhausted;
3. **Agreed request answered**: after a complete request the worker returns the energy-saving action as structured data;
4. **Discovery**: the RAN worker's card is discoverable through the Registry Center with its skill and the Task-T / Negotiation-T extensions.

**Out of scope**: data perception, value decision, orchestration scheduling, network-element execution and effect evaluation of the published five-stage loop (no OpenAN component; `energy-saving-demo` is a separate application with its own vitest suite); the Huawei wireless network agent (not an OpenAN component); center-driven execution of an energy-saving workflow (the sample Host Agent only produces `private-line-complaint` requests, see S4 §2.2).

**Realization**: the RAN worker is openan-demo `mockagent` instance `energy-saving-stub`, run with its A2A-T SDK pointed at the Mock LLM so that the real validation and negotiation code of the SDK decides the outcome. The test is the Negotiation-T client and uses the a2a-t-sdk for the Task-T and Negotiation-T content and the a2a-sdk for the transport.

**Variants**:

| Variant | Task-T request | Client behaviour | Expected |
| --- | --- | --- | --- |
| complete | all slots filled | - | `COMPLETED`, the dataset's `ran-energy-saving` report as a text artifact |
| missing slot | `任务目标` blank | re-send complete with `negotiationContext` ACCEPT | one PROPOSE, then `COMPLETED` |
| rejected | `任务目标` blank | Negotiation-T REJECT message | `CANCELED` |
| exhausted | `任务目标` blank | re-send unchanged with `negotiationContext` ACCEPT, repeatedly | five PROPOSEs, then `FAILED` |

## 2. System Under Test

**Process overview:** One energy-saving request runs the loop end to end. The test reads the RAN worker's card from the Registry Center, builds the Task-T `ran-energy-saving` request with the a2a-t-sdk, and streams it to the `energy-saving-stub` instance on the mockagent gateway. The worker validates the request; when a required slot is blank it raises a Negotiation-T information proposal, and the test answers ACCEPT, REJECT, or re-sends until the round limit, so the task ends `COMPLETED`, `CANCELED` or `FAILED`. On a complete request the worker returns the dataset's energy-saving report as a text artifact. The test asserts the card's Task-T / Negotiation-T extensions, the task state sequence, the proposal metadata (`round`, `maxRounds`, performative) and the artifact/dataset-match structure, never the wording; cleanup clears the Mock LLM captures.

### 2.1 Topology

```
test (pytest)  -- a2a-sdk HTTP+JSON -->  mockagent gateway :9300  /agents/energy-saving-stub/
   |  a2a-t-sdk (Task-T / Negotiation-T content)        |  a2a-t-sdk validation + proposal (A2AT_LLM_BASE_URL -> Mock LLM)
   v                                                  v
Registry Center :5000  <-- cards (register_mockagents.py)      Mock LLM (test-owned)
```

### 2.2 Components and Realization

| Component | Role in S5 | Constraint |
| --- | --- | --- |
| openan-demo `mockagent` gateway (:9300) | RAN worker `energy-saving-stub` (card `mockagent_energy-saving-stub`, org `OpenAN-Stub`, skill `stub-responder`, Task-T / Notification-T / Authorization-T / Negotiation-T extensions) | Started with `MOCK_AGENT_AGENTS_DIR` pointing at the test package's copy of the agents directory in which `energy-saving-stub/agent.json` enables `llm` with `baseUrl=<MOCK_LLM_URL>/v1`; without this the instance never proposes (it falls back to its stub on any LLM failure) |
| `a2a-t-sdk` (inside the worker and in the test) | Task-T slot extraction and content validation, Negotiation-T proposal / accept-reject generation and validation | `>=1.2.0,<2`; the test process installs the same SDK |
| `a2a-sdk` (inside the worker and in the test) | HTTP+JSON transport (`message:stream`), task and artifact events | `>=1.1.2,<2` |
| `registry-center` | Card of the RAN worker | as S1 |
| Mock LLM | Answers the worker's scenario recognition, slot extraction, semantic validation and content validation; refuses the instance's optional simulator call so the stub data path is used | as S1 |

Realization of the published steps:

| Published step | Realized by | LLM-dependent | Observable output |
| --- | --- | --- | --- |
| Intent expressed | test builds the Task-T request with `generate_task_prompt_from_data_with_schema` | yes (slot extraction, Mock) | prompt text with the six slots |
| Intent explored / clarified (Negotiation-T) | worker `validate_task_prompt_and_data_filling` -> missing slot -> `INPUT_REQUIRED` with a `Negotiation-T/information-negotiation/propose/v1` proposal (`round=1`, `maxRounds=5`) | yes (validation, Mock) | task state, status-message metadata |
| Intent delivered | complete request -> stub answer | no (simulator call refused, then the dataset entry answers) | `COMPLETED`, artifact with the report as its text part (repeated under the Task-T extension metadata), `openan.datasetMatch` |
| Execution, evaluation | not realized | - | out of scope |

## 3. Environment and Configuration Contract

| Variable | Usage in S5 |
| --- | --- |
| `REGISTRY_CENTER_URL`, `REGISTRY_ACCESS_TOKEN`, `REGISTRY_VERIFY_TLS` | Card discovery |
| `MOCK_LLM_URL` | The test's own `A2ATClient` points at `<MOCK_LLM_URL>/v1`; rules through `/_control` |
| `MOCKAGENT_GATEWAY_URL` | Worker endpoint `<MOCKAGENT_GATEWAY_URL>/agents/energy-saving-stub/`; readiness `GET /health` |
| `EVIDENCE_DIR` | as S1 |

S5 runs with the Mock LLM only (`SIT_LLM_MODE=mock`; the suite skips S5 otherwise).

## 4. Test Data and Fixtures

| Fixture | Scope | Content | Cleanup |
| --- | --- | --- | --- |
| Energy-saving data | function | `{"operation_type": "Create", "task_description": "...", "task_object": "...", "task_target": "...", "task_context": "...", "expected_output": "..."}` with a unique cell marker; the missing-slot variant sets `task_target` to blank | none |
| Negotiation context | function | taken from the worker's proposal (`id`, `round`, `maxRounds`); replies built with `generate_negotiation_accept_prompt_from_data` / `..._reject_prompt_from_data` (deterministic, no LLM) | none |
| Mock LLM rules | function | default rules: scenario recognition answers `ran-energy-saving` for an energy-saving input, content validation echoes the slots and reports blank ones as `content.param_missing`, negotiation validation passes; the simulator call (`# Role\nYou are the ... simulator`) is refused with HTTP 500 | cleared |
| Registry card | environment (read-only) | `mockagent_energy-saving-stub` registered by the environment bring-up | none |

## 5. Case Matrix

| Case ID | Name | Variant | Priority | Status | Execution |
| --- | --- | --- | --- | --- | --- |
| `[SIT-intent-energy-saving-001]` | Complete Task-T energy-saving request is validated and answered with the saving action | complete | P0 | Ready | smoke |
| `[SIT-intent-energy-saving-002]` | Missing target slot raises one information-negotiation proposal; accepted value completes the request | missing slot | P0 | Ready | smoke |
| `[SIT-intent-energy-saving-003]` | Rejected proposal cancels the request without an answer | rejected | P1 | Ready | full |
| `[SIT-intent-energy-saving-004]` | Unanswered proposals stop after the agreed round limit | exhausted | P1 | Ready | full |

Requirement Link for P0/P1: https://github.com/project-openan/integration-test/issues/34; `Automatable=Yes` for all rows.

### 5.1 Case definitions (preconditions / steps / assertions / cleanup)

Common preconditions: registry, mockagent gateway (with the S5 agents-directory override), Mock LLM up; `SIT_LLM_MODE=mock`; the test holds an `A2ATClient` configured for the Mock LLM and an a2a-sdk client for the worker card read from the registry.

**001 - Complete request (P0)**
- Preconditions: complete data; default rules.
- Steps: (1) `GET /rest/v1/registry-center/agent-cards?organization=OpenAN-Stub&name=mockagent_energy-saving-stub`; (2) build the Task-T request; (3) `POST <gateway>/agents/energy-saving-stub/message:stream` with `metadata.templateUri=Task-T/network-layer/ran-energy-saving/v1`, the prompt under the Task-T extension URI; consume the stream to the final state; (4) read the artifact and its metadata.
- Assertions: (1) one card with skill `stub-responder` and the Task-T and Negotiation-T extension URIs; (2) the generated prompt carries all six slot values and the template URI; (3) the task passes `SUBMITTED` -> `WORKING` -> `COMPLETED`, never `INPUT_REQUIRED`; (4) `artifacts[0]` carries the dataset's `ran-energy-saving` report as a text part with the sections `任务执行结果` and `节能增益`, and the same text under the Task-T extension metadata, and `artifacts[0].metadata["openan.datasetMatch"]` parses to an object whose `dataset` is `seed` or `expanded`. mockagent selects its stub in the order LLM -> dataset match -> variant pool (`mockagent_engine/agent/executor.py` `_select_stub`): the Mock LLM refuses the simulator call and the dataset entry answers with text, so the structured `energyManagement.EnergySaving` values of the agent's `stubVariants` are not delivered.
- Cleanup: clear Mock LLM captures.

**002 - Missing slot, accepted (P0)**
- Preconditions: `task_target` blank.
- Steps: (1) send the request as in 001 and read the stream; (2) read the `INPUT_REQUIRED` status message metadata; (3) answer the proposal by re-sending the completed Task-T request on the same task and context, carrying the proposal's `negotiationContext` with performative `ACCEPT` (this is how the mockagent worker receives an acceptance); (4) read the final state and artifact.
- Assertions: (1) the task reaches `INPUT_REQUIRED` (not terminal for the client) and no artifact is delivered before it; (2) the status-message metadata has `templateUri=Negotiation-T/information-negotiation/propose/v1`, `negotiationContext.round=1`, `maxRounds=5`, `performative=PROPOSE`, and the proposal text lists the missing target slot (`任务目标`) as a required information item; (3) the re-sent request is validated without a second proposal; (4) the final state is `COMPLETED` with the energy-saving report artifact of 001.
- Cleanup: clear captures.

**003 - Rejected (P1)**
- Preconditions: `task_target` blank.
- Steps: (1) send the request and read the `INPUT_REQUIRED` state; (2) reply with a REJECT message carrying the same `negotiationContext` with performative `REJECT`.
- Assertions: (1) one proposal as in 002; (2) the final state is `CANCELED` with a status message stating the client rejected the negotiation, and no artifact was delivered.
- Cleanup: clear captures.

**004 - Rounds exhausted (P1)**
- Preconditions: `task_target` blank.
- Steps: (1) send the request; (2) each time the worker proposes, re-send the unchanged request on the same task with the carried `negotiationContext` (performative `ACCEPT`); the worker raises the next proposal with `round+1`; count the proposals until a terminal state; (3) read the terminal state and message.
- Assertions: (2) exactly five `INPUT_REQUIRED` proposals with `round` 1..5 and `maxRounds=5`; (3) the terminal state is `FAILED` with a status message stating the negotiation rounds are exhausted; no artifact.
- Cleanup: clear captures.

## 6. Assertion and Evidence Rules

As S1 §6. The worker's stub data is asserted by key presence and the dataset-match object, never by wording; negotiation rounds are asserted from the carried `negotiationContext`, never from timing.

## 7. Tags, Naming, and Code Layout

Test file `e2e/system-integration/test_intent_energy_saving.py`; shared clients in `e2e/system-integration/utils/`; tags as S1 §7; `components` includes `mockagent`, `registry-center`, `a2a-t-sdk`.

## 8. Execution, CI Mapping, and Gates

| Trigger | S5 subset |
| --- | --- |
| Daily build | smoke: 001, 002 |
| RC / pre-release | full: 001-004 |

Serial execution only (Mock LLM rules and captures are process-wide).

## 9. Open Items

| # | Item | Owner | Impact |
| --- | --- | --- | --- |
| 1 | A center-driven energy-saving workflow needs a Host Agent able to produce `ran-energy-saving` Task-T requests (the sample only produces `private-line-complaint`) and a worker with an executor; tracked as a capability gap, not a test blocker | orchestration-center WG | When available, S5 gains an orchestration-driven variant |
