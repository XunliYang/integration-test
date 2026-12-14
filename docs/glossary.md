# OpenAN Integration Testing

Language for the `integration-test` repository: how test plans, case tables and automation code name the things that take part in a cross-component test of OpenAN.

## Language

### Business and scenarios

**Scenario**:
One business closed loop taken from a published OpenAN use case (openan.dev best practices) that SIT verifies end to end; its case IDs are `SIT-<scenario>-<number>`.
_Avoid_: use case, case (that is the published source), feature (that is a FIT unit)

**Scenario slug**:
The short kebab-case name of a scenario that forms the ID segment in `SIT-<scenario>-<number>` (for example `complaint-handling`).
_Avoid_: module, topic (those are FIT ID segments)

**Realization**:
The mapping of a scenario's business steps onto the OpenAN components that actually implement them, stating which steps are executed by a real component and which are only answered by a stub. A scenario specification is incomplete without it.
_Avoid_: implementation, mapping table

**Intent**:
The natural-language business request that enters OpenAN and that the centers and agents work on; it is the only business object a test can submit or observe. Call-center tickets, process-center work orders and element-management systems named in the use cases have no counterpart inside OpenAN.
_Avoid_: ticket, complaint, work order, EOMS/OMC request

### Components and agents

**Host Agent**:
The agent that receives an intent together with a PSOP and executes the workflow by calling workers over A2A-T.
_Avoid_: host, orchestrator agent, complaint-handling agent

**Worker**:
Any agent a Host Agent calls over A2A-T while executing a workflow, whether it is a shipped sample agent or a stub instance. The business role named in a use case (billing, CDN, RAN, OMC) is a label on the worker, not a different kind of component.
_Avoid_: domain agent, vendor agent, OMC agent, downstream agent

**Orchestration-driven execution**:
An execution that the Orchestration Center starts: it selects or loads a PSOP and dispatches it to the Host Agent, streaming events back to the caller.
_Avoid_: center dispatch path, approach B

**Direct invocation**:
An execution that a caller starts by sending the A2A-T request straight to the Host Agent, with the Orchestration Center taking no part in driving it.
_Avoid_: direct path, approach A

### Test doubles

**Mock LLM**:
A test-owned service that speaks the OpenAI-compatible API and answers each request with a fixed scripted response, so that every component configured to use it behaves deterministically. No OpenAN component has a built-in mock mode; the Mock LLM is the only way to make LLM-dependent paths deterministic.
_Avoid_: fake LLM, USE_MOCK_LLM, stub LLM, mock mode

## Quick reference

### Protocol and execution terms

| Term | Meaning |
| --- | --- |
| **A2A-T** | Agent-to-Agent for Telecom - the protocol the Host Agent and its workers speak; its content templates are provided by the `a2a-t-sdk`. |
| **Task-T** | The basic A2A-T task request; a workflow step generates one Task-T prompt per worker. |
| **Negotiation-T** | The A2A-T clarification exchange: a worker raises an information `PROPOSE` and the client answers `ACCEPT`, `REJECT` or `ABORT`, or keeps re-sending until the round limit. |
| **Authorization-T** | The A2A-T policy message that delivers an authorization policy to a worker; S2's `SpnExtensionLifecycle` sends it at Host Agent start. |
| **Notification-T** | The A2A-T subscription/push pair: a subscriber registers, and the worker pushes an artifact such as `recovery-result` to it. |
| **PSOP** | The workflow definition the Orchestration Center stores, recalls and dispatches to a Host Agent, which executes it step by step; identified by `psop_id` and versioned by `revision`. |
| **SelfLoop** | A Host Agent step that the Host Agent itself executes (aggregation, routing, expert handoff) instead of calling a worker. |
| **SSE** | Server-Sent Events - the stream that carries `start`, `task_request`, `agent_response`, `step_start` / `step_complete`, `route_decision`, `complete` and `error` frames. |
| **AgentCard** | The Registry Center record for an agent: organization, name, URL, supported skills, protocol extensions and a JWS signature. |
| **Artifact** | The result payload a worker returns for a Task-T request (a text part, a data part, or both) plus metadata such as `openan.datasetMatch`. |

### Domain terms

| Term | Meaning |
| --- | --- |
| **SPN** | Slicing Packet Network - the transport network that carries the enterprise dedicated line; a label on the two sample SPN workers. |
| **RAN** | Radio Access Network - the domain of the energy-saving worker. |
| **Dedicated line** | An enterprise leased line between two sites; its near and far ends are the two diagnosis targets of the SPN scenarios. |
| **Near-end / far-end** | The two ends of the dedicated line; the diagnosis evidence comes from their readings. |

### Published-use-case names (no OpenAN counterpart)

These names appear in the published OpenAN use cases. None of them is an OpenAN component: a test never invokes one and never observes one directly.

| Name | What it names in the published case | Standing in this repository |
| --- | --- | --- |
| **WAIMO** | The operator's smart O&M platform, acting as the fault center in the Guangdong Phase 2 case: it grabs the ticket and dispatches it to the transmission workbench. | No OpenAN component; the fault-center role is a business label, and SIT drives the Host Agent instead of a WAIMO agent. |
| **EOMS** | Electric Operation Maintenance System - the operator's electronic O&M / process center in the Guangdong, Henan and home-broadband cases. | No OpenAN component; there is no ticket to submit and no write-back to await. A test's only business object is the Intent. |
| **OMC / NCE** | Operations and Maintenance Center / Network Cloud Engine - the operator's SPN network management system in the Guangdong case. | No OpenAN component; the SPN workers are sample agents, and recovery is a fixed sample artifact, not an OMC action. |
| **10086** | The operator's customer-service call center in the complaint cases. | A label for the published intake source, not an endpoint; the test submits an Intent to the center. |
| **NOC** | Network Operations Center - the human expert endpoint in the home-broadband case. | Realized as the Host Agent's `expert_handoff` SelfLoop step, which receives the diagnostic context; no outbound call exists. |
