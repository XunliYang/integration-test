# SIT Specification S3: Cross-Domain Collaborative Complaint Handling Without a Pre-Coded Workflow

> *Version: v0.3 (Draft)*
> *Milestone: `26-winter` | Archive path: `docs/plans/26-winter/sit-specs/`*
> *Maintained by: OpenAN Integration Testing Working Group*
> *Language: English*
> *Scenario slug: `cross-domain-complaint` - Case IDs: `[SIT-cross-domain-complaint-<number>]`*
> *Scenario baseline: [sit-scenarios.md](../sit-scenarios.md) S3*
> *Governance baseline: [OpenAN Integration Testing Process and Framework](../../../OpenAN%20Integration%20Testing%20Process%20and%20Framework.md) (cited as "Framework" below)*
> *Terms: [glossary.md](../../../glossary.md)*

---

## 1. Scope

This specification defines the SIT requirements for scenario S3, derived from "China Mobile Henan", Practice 1 (https://openan.dev/best-practices/henan-mobile-openan-usecase.html): a cross-domain collaborative complaint handling agent that, in the published case, moves "from fixed interfaces to dynamic self-negotiation" and handles problems that no pre-coded workflow covers.

**In scope** - the OpenAN realization of "no pre-coded workflow":

1. **Workflow generation**: the Orchestration Center turns a novel complaint Intent into a PSOP (`POST /api/v1/orchestrate/intent`), binding each task to a registered agent skill, and saves it;
2. **Workflow recall**: the saved PSOP is selected again by Intent (`POST /api/v1/orchestrate/search`, `POST /rest/v1/orchestrate/retrieve-by-intent`) and by the intent-driven execution entry (`POST /api/v1/orchestrate/execute`), which searches and dispatches without generating;
3. **Dynamic collaboration**: the generated workflow executes on the sample Host Agent with the SPN workers, including the Negotiation-T the sample implements;
4. **Recall on the Host Agent**: a direct invocation that carries only an Intent makes the Host Agent search and load the workflow itself.

**Out of scope**: the 10086 call center, the EOMS process center and the group-province two-tier deployment of the published case (operator systems and deployment properties without an OpenAN component); the four published domain agent types (no OpenAN agent implements them - the workers are the orchestration-center sample agents); fixed-workflow broadband complaint handling (S4); single-city diagnosis details (S1); negotiation outcome variants (S2).

**Variants**:

| Variant | Intent | Generated PSOP | Expected |
| --- | --- | --- | --- |
| novel, single domain | marker A | `diagnosis_city2` -> Host Agent SelfLoop | generated, recalled, executed |
| novel, two domains | marker B | `diagnosis_city1` ‖ `diagnosis_city2` -> Host Agent SelfLoop | generated, recalled, executed |
| unrelated | marker Z | none (Mock LLM selects no workflow) | no match, nothing executed |
| invalid generation | marker X | Mock LLM returns a skill token that is not in the catalog | rejected 422, nothing saved |

## 2. System Under Test

**Process overview:** One novel Intent runs the loop end to end. The test posts the Intent to the Orchestration Center; `PsopGenerator` sends it, together with the catalog of registered agent skills, to the Mock LLM, validates the returned PSOP, resolves its skill tokens to real agent and skill names, and saves it. The saved PSOP is recalled by Intent through `search` / `retrieve-by-intent` or by the intent-driven execution entry, dispatched to the Host Agent, and executed against the SPN workers over Task-T and Negotiation-T; the direct-invocation variant gives the Host Agent only the Intent, so the Host Agent performs the recall itself. The test reads the generation response, the stored PSOP, the recall result, the SSE stream and the execution record, asserting identifiers, step sets and agent/skill names rather than generated wording; teardown deletes every PSOP created in the case and clears Mock LLM rules.

### 2.1 Topology

```
test (pytest) --POST /api/v1/orchestrate/intent-->  Orchestration Center :5001  --(LLM)-->  Mock LLM
   |          --POST /api/v1/orchestrate/search-->         |  saves PSOP (source=ai_intent)
   |          --POST /api/v1/orchestrate/execute-->        |
   |          --POST <Host Agent>/message:stream (intent only)-->  Host Agent :8904 --> POST /api/v1/orchestrate/search (center)
   v                                                        v
Registry Center :5000                              SPN Domain Agent City1 / City2
```

### 2.2 Components and Realization

Same components as S1 §2.2 (`registry-center`, `orchestration-center` backend and `samples`, `workflow-exec-engine`, `a2a-t-sdk`, Mock LLM).

Realization of the published capability:

| Published capability | Realized by | LLM-dependent | Observable output |
| --- | --- | --- | --- |
| Known issues handled by workflows | S1 / S2 / S4 | - | - |
| A problem without a pre-coded workflow | `PsopGenerator`: the Intent and a catalog of registered agent skills are sent to the chat model; the model answers a PSOP whose tasks reference catalog skill tokens; the generator resolves tokens to real agent / skill names, validates the graph and saves the PSOP | yes (one call; the Mock LLM answers from its rule table and resolves the tokens from the catalog in the prompt) | `201` with the saved PSOP (`source=ai_intent`, `user_intent` set, real agent and skill names) |
| Workflow recall | `WorkflowRetrieval`: the chat model selects PSOP names from the saved list | yes | `data[]` of `WorkflowSearchResult` ordered by the model's answer |
| Autonomous negotiation with domain agents | Negotiation-T between the Host Agent and the sample workers (S2) | yes | `negotiation_*` frames |
| Group-province two-tier registry and orchestration | not realized by any component | - | out of scope |

Generator constraints the cases rely on: the model never sees real agent names, only tokens (`s1`, `s2`, ...) assigned to the registered skills in sorted order; a token outside the catalog, an invalid graph or an empty task list is rejected deterministically with 422 after two attempts; a PSOP must reference only skills of registered cards.

## 3. Environment and Configuration Contract

Identical to S1 §3. The center's `models.yaml` chat model points at the Mock LLM, which therefore serves both the generator and the retrieval calls.

## 4. Test Data and Fixtures

| Fixture | Scope | Content | Cleanup |
| --- | --- | --- | --- |
| Intents | function | Three marker Intents (A, B, Z) and one invalid-generation Intent (X), each a fixed string with a unique per-run suffix | none |
| Mock LLM generation rules | function | Intent marker -> PSOP template written with agent and skill names; the Mock LLM resolves `s<n>` tokens from the `## Available capabilities` catalog of the request; marker X -> token `s99` | cleared |
| Mock LLM retrieval rules | function | Intent marker -> JSON array of PSOP names (`[A]`, `[B]`, `[Z] -> []`) | cleared |
| Generated PSOPs | function | Saved by the center with generated IDs | `DELETE /rest/v1/orchestrate/workflows/{id}` for every ID created in the case |
| Execution records | environment | Records are not deletable by non-admin; each case filters by its own `psop_id` | none |

## 5. Case Matrix

| Case ID | Name | Variant | Priority | Status | Execution |
| --- | --- | --- | --- | --- | --- |
| `[SIT-cross-domain-complaint-001]` | Novel Intent is generated into a saved PSOP and executed to completion | B | P0 | Ready | smoke |
| `[SIT-cross-domain-complaint-002]` | Generated PSOP is recalled by Intent and executed by the intent-driven entry | A | P0 | Ready | smoke |
| `[SIT-cross-domain-complaint-003]` | Intent with no matching workflow returns no match and executes nothing | Z | P1 | Ready | full |
| `[SIT-cross-domain-complaint-004]` | Two generated workflows are recalled only by their own Intent | A + B | P1 | Ready | full |
| `[SIT-cross-domain-complaint-005]` | Generation referencing a skill outside the catalog is rejected and nothing is saved | X | P1 | Ready | full |
| `[SIT-cross-domain-complaint-006]` | Direct invocation with an Intent only makes the Host Agent recall and execute the workflow | A, direct | P1 | Ready | full |
| `[SIT-cross-domain-complaint-007]` | Two concurrent novel Intents execute isolated workflows | A + B concurrent | P2 | Ready | full |
| `[SIT-cross-domain-complaint-008]` | Real LLM: generated PSOP validates and executes (structure only) | B, `llm=real` | P2 | Ready | slow |

Requirement Link for P0/P1: https://github.com/project-openan/integration-test/issues/34; `Automatable=Yes` for all rows.

### 5.1 Case definitions (preconditions / steps / assertions / cleanup)

Common preconditions as in S1; the test holds a center Bearer token (`POST /api/v1/auth/token`; `/api/v1/*` accepts no cookie).

**001 - Generate and execute a novel two-domain workflow (P0)**
- Preconditions: generation rule for marker B -> the two-city template (`diagnosis_city1`, `diagnosis_city2`, `merge_analysis` SelfLoop on `Host Agent` / `result-aggregation`).
- Steps: (1) `POST /api/v1/orchestrate/intent {"intent": "<marker B>", "name": "<unique>"}`; (2) `GET /api/v1/orchestrate/psop/{id}`; (3) `GET /rest/v1/orchestrate/execute?psop_id={id}`; read the stream; (4) read the execution record for the PSOP.
- Assertions: (1) `201`, envelope `status=success`, `data.source=ai_intent`, `data.user_intent` equals the Intent, `data.name` equals the requested name, every task's `agent` is a registered card name (`SPN Domain Agent City1`, `SPN Domain Agent City2` or `Host Agent`) with a skill that card declares, no `s<n>` token remains, and the steps equal the template's; (2) the stored PSOP equals (1) and carries a `revision`; (3) the stream ends with `complete`; City1 negotiates once (ACCEPT), City2 does not, `merge_analysis` is requested after both diagnosis steps complete; (4) the record `status=success` with three successful steps.
- Cleanup: delete the PSOP; clear rules.

**002 - Recall and intent-driven execution (P0)**
- Preconditions: generation rule for marker A -> single-step `diagnosis_city2` plus a Host Agent SelfLoop; retrieval rule marker A -> `[<name>]`.
- Steps: (1) generate PSOP A as in 001; (2) `POST /api/v1/orchestrate/search {"intent": "<marker A>", "top_n": 3}`; (3) `POST /rest/v1/orchestrate/retrieve-by-intent {"user_intent": "<marker A>"}`; (4) `POST /api/v1/orchestrate/execute {"task": "<marker A>"}`; read the stream; (5) read the execution record.
- Assertions: (1) `201`; (2) `data[0].workflow_id` equals A's id and no other result; (3) `data.id` equals A's id; (4) the stream starts with `start`(`phase=searching`), then `start`(`phase=loading`, `workflow_id=A`), then `dispatching`, and ends with `complete`; no new PSOP is generated (workflow count unchanged); (5) the record for A `status=success`.
- Cleanup: delete the PSOP; clear rules.

**003 - No matching workflow (P1)**
- Preconditions: retrieval rule marker Z -> `[]`.
- Steps: (1) `POST /api/v1/orchestrate/search {"intent": "<marker Z>"}`; (2) `POST /rest/v1/orchestrate/retrieve-by-intent`; (3) `POST /api/v1/orchestrate/execute {"task": "<marker Z>"}`; read the stream; (4) list execution records before and after.
- Assertions: (1) `200` with `data=[]`; (2) `data=null` and message `No matching workflow found`; (3) the stream carries `start`(`searching`) and one `error` frame with `data.code=PSOP_NOT_FOUND`, nothing else; (4) exactly one execution record was added, with `status=failed`, `error` `PSOP_NOT_FOUND: No matching workflow found` and `step_count=0`: the center records a no-match dispatch as a failed execution (Orchestration Center API Reference, §4 Search and Execute by Intent).
- Cleanup: clear rules.

**004 - Two generated workflows recalled by their own Intent (P1)**
- Preconditions: generation rules for A and B; retrieval rules A -> `[A]`, B -> `[B]`.
- Steps: (1) generate A and B; (2) search for A and for B; (3) execute both by `psop_id`; (4) read both records.
- Assertions: (1) two distinct IDs with the expected step sets; (2) search for A returns only A, search for B only B; (3) both streams end with `complete` and each names exactly its own workers; (4) both records `success`, each with its own `psop_id`.
- Cleanup: delete both PSOPs; clear rules.

**005 - Invalid skill token rejected (P1)**
- Preconditions: generation rule marker X -> PSOP with `skill="s99"`; workflow count recorded.
- Steps: (1) `POST /api/v1/orchestrate/intent {"intent": "<marker X>"}`; (2) list workflows; (3) `GET /_control/requests` and count generation requests for marker X.
- Assertions: (1) `422` with envelope `status=error` and a message naming the invalid catalog skill reference; (2) no workflow was saved; (3) exactly two generation requests were made (the generator's correction retry) - the retry is the component's behaviour, the rejection is deterministic.
- Cleanup: clear rules and captured requests.

**006 - Recall on the Host Agent through direct invocation (P1)**
- Preconditions: PSOP A generated (marker A) with retrieval rule A -> `[A]`; Host Agent URL from the registry.
- Steps: (1) `POST <Host Agent>/message:stream` with a message carrying only the Intent text (no PSOP snapshot, no PSOP id); consume to the final state; (2) `GET /_control/requests`; (3) list execution records for A.
- Assertions: (1) the final task state is `COMPLETED`, the events end with `complete`, `close`, and a `task_request` for `SPN Domain Agent City2` appears; (2) the Host Agent sent exactly one `POST /api/v1/orchestrate/search` for marker A before the first `task_request`, answered with `[A]`; (3) no execution record exists for A (the center did not drive the run).
- Cleanup: delete A; clear rules and captures.

**007 - Concurrent novel Intents stay isolated (P2)**
- Preconditions: A and B generated as in 004.
- Steps: (1) start `POST /api/v1/orchestrate/execute` for A and for B concurrently; read both streams; (2) read both records.
- Assertions: (1) both end with `complete`; A's `task_request` frames name only the City2 worker, B's name both SPN workers and the Host Agent; no `execution_id` value from one stream appears in the other; (2) two records, each `success` with its own `psop_id` and step count.
- Cleanup: delete both PSOPs; clear rules.

**008 - Real LLM (P2, `llm=real`)**
- Preconditions: `SIT_LLM_MODE=real`; no Mock LLM rules.
- Steps: `POST /api/v1/orchestrate/intent` with a natural-language complaint Intent (no marker); if `201`, execute by `psop_id`; read the record.
- Assertions: the response is `201` with a PSOP whose tasks reference only registered agent names and declared skills and whose graph passes `GET /api/v1/orchestrate/psop/{id}`; the execution ends with `complete` or with `error`: one step-level `error` frame names the failed step and the center's execution-outcome `error` frame (`Host Agent task failed`) follows, because the relay adds it to every failed run (`exec_engine.py`, `OrchestrationEngine.events`) (a real-model planning defect is reported, not hidden); when it completes, the record is `success`. No wording is asserted.
- Cleanup: delete the PSOP if one was saved.

## 6. Assertion and Evidence Rules

As S1 §6, plus: generation and retrieval results are asserted by structure (IDs, step sets, agent and skill names, `source`, `user_intent`), never by generated descriptions; the Mock LLM's captured requests are used only to prove ordering (006) and retry counts (005).

## 7. Tags, Naming, and Code Layout

Test file `e2e/system-integration/test_cross_domain_complaint.py`; shared clients in `e2e/system-integration/utils/`; tags as S1 §7 with `llm=real` on 008.

## 8. Execution, CI Mapping, and Gates

| Trigger | S3 subset |
| --- | --- |
| Daily build | smoke: 001, 002 |
| RC / pre-release | full: 001-007; slow: 008 when a real LLM is configured |

Serial execution only: Mock LLM rules are process-wide.

## 9. Open Items

None.
