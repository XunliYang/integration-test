# OpenAN SIT Scenario Inventory

> *Version: v0.3 (Draft)*
> *Milestone: `26-winter` | Archive path: `docs/plans/26-winter/` (version-specific SIT design artifacts)*
> *Maintained by: OpenAN Integration Testing Working Group*
> *Language: English*
> *Status: scenario baseline with six scenarios extracted from the published OpenAN use cases. Five have a runnable realization on OpenAN components and carry a specification; one (S6) is registered without code until a runnable component exists. Terms follow the repository [glossary.md](../../glossary.md).*

---

## 1. Purpose

This document enumerates the distinct application scenarios for System Integration Testing (SIT), derived from the published OpenAN best-practice use cases. It is the scenario baseline for the per-scenario specifications and the `26-winter` release test plan.

Every scenario is recorded together with its **Realization**: the OpenAN components that actually execute its business steps. A scenario whose steps have no component behind it is registered but not coded (see S6).

Sources (https://openan.dev/best-practices.html, verified 2026-12-01):

| Case | Title | URL | Scenarios derived |
| --- | --- | --- | --- |
| Case 1 | Home Broadband Complaint Handling (multi-agent example) | https://openan.dev/best-practices/usecase.html | S4 |
| Case 2 | China Mobile Henan: From Operations Automation to E2E Collaborative Autonomy | https://openan.dev/best-practices/henan-mobile-openan-usecase.html | S3 (Practice 1), S5 (Practice 2) |
| Case 3 | China Mobile Guangdong: A2A-T Cross-City SPN Dedicated-Line Complaint Handling | https://openan.dev/best-practices/guangdong-mobile-a2at-usecase.html | S1 (Phase 1), S2 (Phase 2) |
| Case 4 | Cross-Domain Fault Handling via A2A-T (CMCC Fujian, P&E + wireless) | https://openan.dev/best-practices/cross-domain-fault-handling-via-a2a-t.html | S6 |

The page https://openan.dev/best-practices/e2e-complaint-handling-automation.html (transmission-domain complaint automation, CMCC Guangdong) is not linked from the best-practices index and repeats the metrics of Case 3; it is recorded here as a footnote source and yields no separate scenario.

## 2. Scenario Splitting Criterion

A SIT scenario is defined by the combination of:

1. **Business closed-loop scope** under test, stated in OpenAN terms: which intent enters, which terminal outcome is expected (diagnosis only vs. diagnosis + aggregation + authorized follow-up);
2. **Realization**: the real OpenAN component chain that executes the closed loop - which component receives the intent (Orchestration Center or Host Agent directly), which Host Agent runs the workflow, which workers answer, and which steps depend on an LLM;
3. **Protocol capability set** exercised by component code (Task-T only vs. Task-T + Negotiation-T vs. Task-T + Negotiation-T + the Authorization-T / Notification-T lifecycle).

Workflow branches and sub-flows inside one scenario (for example the two diagnosis cities in S2, or the two integration approaches in S1) are **scenario variants**, not separate scenarios. This criterion is applied uniformly to all cases.

## 3. Scenario Inventory (6 scenarios)

Scenarios are ordered by how completely OpenAN components realize them; the order is also the implementation order.

| # | Scenario | Slug (for `SIT-<scenario>-<number>`) | Source | Realization on OpenAN components | Specification |
| --- | --- | --- | --- | --- | --- |
| S1 | SPN dedicated-line complaint, single city: direct invocation and orchestration-driven execution | `spn-line-diagnosis` | Case 3, Phase 1 | Complete - orchestration-center sample Host Agent + SPN Domain Agent workers; Negotiation-T implemented in sample code | [v0.3](sit-specs/spn-line-diagnosis.md) |
| S2 | SPN dedicated-line complaint, cross-city full process: parallel diagnosis, aggregation, authorization and notification lifecycle | `spn-line-full-process` | Case 3, Phase 2 | Complete for diagnosis and aggregation; Authorization-T / Notification-T as the sample lifecycle between Host Agent and workers | [v0.3](sit-specs/spn-line-full-process.md) |
| S3 | Cross-domain collaborative complaint handling without a pre-coded workflow | `cross-domain-complaint` | Case 2, Practice 1 | Complete - Orchestration Center generates the PSOP from the intent, Host Agent executes it, Negotiation-T with the sample workers | [v0.3](sit-specs/cross-domain-complaint.md) |
| S4 | Home broadband complaint handling | `complaint-handling` | Case 1 | Complete - Orchestration Center intent-to-PSOP and workflow recall, Host Agent execution, workers provided by openan-demo `mockagent` instances | [v0.3](sit-specs/complaint-handling.md) |
| S5 | Intent-driven RAN energy saving | `intent-energy-saving` | Case 2, Practice 2 | Partial - Task-T and Negotiation-T content for RAN energy saving is real (a2a-t-sdk templates, mockagent `energy-saving-stub`); network-element execution and effect evaluation have no OpenAN component and are out of scope | [v0.3](sit-specs/intent-energy-saving.md) |
| S6 | Cross-domain fault handling (P&E + wireless) | `cross-domain-fault-handling` | Case 4 | None - only AN L4 AgentCards exist (orchestration-center `spg_an_l4_agents.yaml`, openan-demo mockagent `an-l4-cross-domain-fault-management-agent`); no executor implements the collaboration | none (registered only) |

The `[SIT-complaint-handling-001]` slug is unchanged from `docs/templates/testcases-template.csv`; the S-number order above does not affect case IDs.

### S1 - SPN dedicated-line complaint, single city (Phase 1)

- **Closed-loop scope**: a dedicated-line complaint intent enters, one SPN domain worker diagnoses it, the Host Agent returns the diagnosis; the human expert confirmation of the published case is the test's assertion on the returned conclusion. No repair in scope.
- **Realization**: orchestration-center `samples` - `Host Agent` (`https://127.0.0.1:8904`) and `SPN Domain Agent City1` (`https://127.0.0.1:26335/a2a/json`), started by `python -m samples.start_agents_server`. The PSOP is `psop_spn_cross_city_diagnosis` reduced to one diagnosis step (or the bundled two-step template executed for one city). LLM-dependent steps (Task-T content generation, diagnosis text, SelfLoop aggregation) are driven by the Mock LLM.
- **Protocol capabilities**: registration, agent discovery, Task-T, and Negotiation-T as implemented by the sample code (the worker proposes when the Task-T slots `任务对象` / `任务上下文` are missing; the Host Agent answers ACCEPT / REJECT / ABORT).
- **Variants**: the two integration approaches validated in the published case - (a) **direct invocation**: the test sends the A2A-T request to the Host Agent; (b) **orchestration-driven execution**: the test calls the Orchestration Center, which dispatches to the same Host Agent and streams the execution.

### S2 - SPN dedicated-line complaint, cross-city full process (Phase 2)

- **Closed-loop scope**: the workbench (Host Agent) sends the diagnosis to two SPN domain workers in parallel, aggregates both results, and the authorization / notification lifecycle between Host Agent and workers runs as the sample implements it.
- **Realization**: the bundled template `samples/workflow_templates/spn_cross_city_diagnosis.json` (`diagnosis_city1` ‖ `diagnosis_city2` -> `merge_analysis` SelfLoop) executed by the sample Host Agent with both SPN workers; `SpnExtensionLifecycle` on the Host Agent sends an Authorization-T policy and opens Notification-T subscriptions to the workers; the workers accept the policy and stream a `recovery-result` artifact on the subscription.
- **Protocol capabilities**: basic capabilities plus Negotiation-T, Authorization-T and Notification-T.
- **Variants**: negotiation outcomes (accept / reject / abort / ACCEPT failing worker-side validation); one worker unavailable during parallel diagnosis; the notification lifecycle observed from the test's own Subscription.
- **Why separate from S1**: closed-loop scope (parallel + aggregation + lifecycle vs. single diagnosis) and protocol capability set differ; S1 is the capability-stage predecessor.

### S3 - Cross-domain collaborative complaint handling without a pre-coded workflow

- **Closed-loop scope**: a complaint intent that has no saved workflow is turned into a workflow by the Orchestration Center, executed by the Host Agent, and the collaboration with the domain workers is settled through Negotiation-T rather than a pre-coded exchange.
- **Realization**: `POST /api/v1/orchestrate/intent` (PSOP generated from the intent and saved), `POST /api/v1/orchestrate/search` (recall of the generated PSOP), orchestration-driven execution through the sample Host Agent and SPN workers; the Mock LLM returns a fixed PSOP per intent. The published group-province tiering is a deployment property of the operator and is not realized by any component; it is out of scope.
- **Protocol capabilities**: intent-to-workflow generation, workflow recall, Task-T, Negotiation-T with every terminal outcome.
- **Variants**: generated PSOP executed as generated; negotiation accepted / rejected / aborted; domain-worker combinations expressed as different generated PSOPs.

### S4 - Home broadband complaint handling

- **Closed-loop scope**: a call-center-style intent is classified into one of two branches (outage/billing or streaming/speed), the matching workflow is recalled, three workers per branch produce a diagnosis, and an unresolved intent takes the escalation branch instead of autonomous closure.
- **Realization**: Orchestration Center (`POST /api/v1/orchestrate/intent` creates one PSOP per branch, `POST /api/v1/orchestrate/search` recalls by intent, `GET /rest/v1/orchestrate/execute` runs the recalled PSOP), sample Host Agent executes with conditional `next` edges (the Host Agent's `on_route` decision is driven by the Mock LLM), and the workers are openan-demo `mockagent` instances (`fault-diagnosis-stub`, `wireless-domain-stub`, `livestream-stub`, `recovery-stub`) answering from their stub datasets. The business names Customer Care / Billing / CDN / Vendor FAN and the NOC expert endpoint are labels on these workers and branches; OpenAN ships no agent of those names.
- **Protocol capabilities**: intent-to-workflow generation, workflow recall, Task-T; no negotiation in the main path.
- **Variants**: branch A vs. branch B; escalation branch vs. autonomous closure; a required worker unavailable.
- **Why one scenario, not two**: both branches share the same closed-loop scope, realization and protocol capability set; they differ only in which PSOP is recalled.

### S5 - Intent-driven RAN energy saving

- **Closed-loop scope**: an energy-saving intent is expressed as a Task-T `ran-energy-saving` request, the feasibility / information / target of the request are negotiated with the RAN worker, and the agreed request is delivered. The published perception -> decision -> scheduling -> element execution -> evaluation loop has no OpenAN component beyond this; `energy-saving-demo` (a separate application) is out of scope.
- **Realization**: a2a-t-sdk templates and slots for `ran-energy-saving` and the Negotiation-T families; openan-demo `mockagent` `energy-saving-stub` as the RAN worker (Task-T validation and Negotiation-T proposals, stub replies); the Orchestration Center registry for discovery.
- **Protocol capabilities**: Task-T with the energy-saving template, Negotiation-T (feasibility / information / target).
- **Variants**: negotiation type; missing-slot proposal answered vs. rounds exhausted.
- **Note**: the only non-complaint scenario; only the part with a component realization is specified.

### S6 - Cross-domain fault handling (P&E + wireless)

- **Closed-loop scope**: cross-domain fault collaboration between power-environment and wireless agents.
- **Realization**: none. The published page gives metrics only; OpenAN has AN L4 AgentCards for cross-domain fault management (orchestration-center `samples/agentcard/spg_an_l4_agents.yaml`, marked "PLANNING CATALOG ONLY"; openan-demo `mockagent` `an-l4-cross-domain-fault-management-agent`) but no executor, workflow or dataset that implements the collaboration.
- **Status**: registered so the inventory covers every published case; no specification and no case rows until a runnable realization exists.

## 4. Cross-Cutting Variant Dimensions

These are not independent scenarios; they are variant axes covered inside each scenario specification:

| Dimension | Values |
| --- | --- |
| Execution entry | Orchestration-driven execution (Orchestration Center selects or loads the PSOP and dispatches) vs. direct invocation (the caller sends the A2A-T request to the Host Agent) |
| Workflow source | Saved PSOP recalled by intent vs. PSOP generated from the intent vs. bundled template |
| Collaboration mode | Fixed Task-T exchange vs. Negotiation-T (accept / reject / abort / unresolved accept; round limit on the mockagent worker) |
| Authorization and notification | Authorization-T policy delivered and Notification-T subscription opened by the Host Agent lifecycle, observed through the worker's `recovery-result` artifact |
| Worker source | orchestration-center sample agents vs. openan-demo `mockagent` instances |
| LLM mode | Mock LLM (deterministic; every gating case) vs. real LLM API (non-gating variant cases; structure and state assertions only) |
| Human in the loop | Autonomous closure vs. escalation branch (S4); expert confirmation of the diagnosis is the test's assertion, not a component step |

## 5. Scope Boundary and Next Steps

- This document fixes **what** the SIT scenarios are and **why** they are split this way. Per-scenario specifications live in `docs/plans/26-winter/sit-specs/<slug>.md`, one file per scenario, each stating its Realization, its variants, the applicable cross-cutting dimensions and its case matrix, consistent with `docs/OpenAN Integration Testing Process and Framework.md` (naming §6.1, case rules §6.3, tags §6.4, env contract §6.6, gates §8).
- Case IDs use `[SIT-<slug>-<number>]` with the slugs in §3. Case rows are archived in `docs/plans/26-winter/testcases-system-integration.csv`; the release plan is `docs/plans/26-winter/system-integration-test-plan.md`. The number of rows per scenario follows what the Realization can assert, not a fixed quota.
- Automation code lives in `e2e/system-integration/` with one test file per scenario (`test_<slug>.py`), shared clients in `e2e/system-integration/utils/` and the Mock LLM in `e2e/system-integration/utils/mock_llm/`; the package orchestration document is `e2e/system-integration/README.md`.
- The design decisions behind this inventory are: the Mock LLM as the only deterministic LLM mode; an environment-provided stack; openan-demo as a test dependency rather than an object under test.

## 6. Registered Scenario Without a Runnable Realization

S6 (`cross-domain-fault-handling`) is registered in §3 for completeness of the published-case coverage. It receives no specification and no case rows until a component provides a runnable realization; when one does, the specification, the CSV and this inventory must land in the same change.
