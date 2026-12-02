# A2A-T SDK Test Plan (Negotiation Enhancement, Authorization-T, High-Value Scenario Templates)

> Version: v0.4 | Date: 2026-12-01 | Author: A2A-T SDK WG test owner (Xunli Yang) | Review status: Pending review
> Related feature proposal: [a2a-t-sdk-python#33](https://github.com/project-openan/a2a-t-sdk-python/issues/33) · [a2a-t-sdk-python#34](https://github.com/project-openan/a2a-t-sdk-python/issues/34) · [a2a-t-sdk-python#35](https://github.com/project-openan/a2a-t-sdk-python/issues/35) · [a2a-t-sdk-java#81](https://github.com/project-openan/a2a-t-sdk-java/issues/81) · [a2a-t-sdk-java#82](https://github.com/project-openan/a2a-t-sdk-java/issues/82) (tracked in [integration-test#16](https://github.com/project-openan/integration-test/issues/16), [integration-test#17](https://github.com/project-openan/integration-test/issues/17), [integration-test#18](https://github.com/project-openan/integration-test/issues/18)) | Version milestone: `26-winter`
> Archive path: `docs/plans/26-winter/` (merged via PR after review approval)

---

## 1. Overview

### 1.1 Purpose

This plan defines the Feature Integration Test (FIT) and the DFX checks for `a2a-t-sdk` in the `26-winter` milestone. The feature has two implementations that must behave the same way: `a2a-t-sdk-python` (distribution `a2a-t-sdk` 1.2.1, module `a2a_t`, Python >= 3.12) and `a2a-t-sdk-java` (`net.openan.a2a-t.sdk` 1.1.1, JDK 17, ten Maven modules).

Both are in-process libraries. They generate and validate the A2A-T prompt messages (Task-T, Notification-T, Authorization-T, Negotiation-T) and render negotiation messages; they provide no transport, agent framework, authentication or key management. Integration tests therefore run each SDK inside a host agent.

The goals verified here are:

1. **Negotiation enhancement (integration-test#17)**: all three negotiation types of TMF IG1453 - Information, Feasibility and Intent Clarification (named `TARGET` in the code and template URIs) - with the four performatives `PROPOSE`, `ACCEPT`, `REJECT`, `ABORT`, run end to end, and the exchanged messages conform to the Negotiation-T templates.
2. **Authorization-T (integration-test#18)**: Authorization-T messages are generated and validated against the authorization-policy template, and an authorization exchange (request, decision, follow-up) runs between two agents. The decision itself comes from a business rule table owned by the test, because the SDK requirement puts the risk-level-to-policy mapping out of scope (see 1.2).
3. **High-Value Scenario (HVS) templates (integration-test#16)**: template-driven Task-T and Notification-T interactions for every template the release ships, in `en-US` and `zh-CN`, with prompt conformance to the bundled templates.
4. **Baseline contract**: Task-T and Notification-T generation and validation agree between the two implementations, and so do the message envelope, the negotiation context and the error catalog.

### 1.2 Scope

**In scope** (aligned with the integration testing boundaries in Framework §5.2):

- FIT driven by test-owned reference agents: every case runs on the Python stack and on the Java stack and asserts the same outcome, except where the two implementations differ on purpose (the legacy Java negotiation API, templates shipped by one SDK only, and the repository samples).
- The three negotiation types and four performatives over a real A2A REST binding (`message:send`, `message:stream`), including reject, abort, multi-round and round-limit paths.
- Authorization-T policy-management messages and the authorization exchange with a test-owned decision table.
- Task-T and Notification-T prompt generation (`from_data` without an LLM, `from_text` through a stub LLM), server-side validation, scenario recognition, slot constraints, the two prompt languages and the custom template source.
- Smoke runs of the repository samples: the documented quick start of each sample, asserting its key observables.
- DFX: compatibility (DFC, including the cross-language interoperability of the two SDKs), security (DFNS), reliability (DFR), diagnosability (DFD), testability (DFT) and performance (DFP).

**Out of scope**:

- Module-level unit tests. Both repositories ship their own (121 pytest files under `tests/` in Python; 148 JUnit 5 test classes in Java) and Framework §5.2 keeps function-level boundary conditions out of integration testing.
- The specialized A2A-T protocol testing of Framework §10: dual-transport equivalence, A2A protocol version compatibility (v1.0/v1.1), large payload handling, concurrent negotiation conflicts and base A2A protocol interoperability. Those belong to `[SIT-a2at-protocol-*]`; this plan's DFC rows cover only the SDK message contract, the reference-agent exchange and the runtime matrix.
- Transport, authentication and key management: the SDKs do not implement them.
- Business decisions: which negotiation type to start, and the mapping from a change operation's risk level to an authorization policy. The requirement issues list both as No-Goals ("such decisions are determined by the agent's business logic", "defined by operator business rules").
- The quality of LLM-generated text. The repositories' live-LLM corpora cover it; every case here asserts structure, never model output.
- The S1-S5 business loops of the System Integration Test plan.

**Deviation recorded for integration-test#18**: the tracking issue describes the FIT scope as "authorization policy enforcement per risk level" and states "Coding Finished". At the pinned revisions neither SDK contains a risk-level model, an auto-approve / human-approval / reject policy, or an enforcement point; both ship a single `Authorization-T/authorization-policy-management/v1` template (add / modify / delete / query a policy). The `dev` branches of both repositories were checked and contain no such logic either. This plan therefore tests what the requirement issues ask the SDK to do - Authorization-T message generation and validation, and the exchange of those messages - and supplies the decision logic in the reference agent. Whether the tracking issue's wording must be corrected is a review question for the A2A-T SDK WG (see §10).

### 1.3 References

| Document | Link/Path |
|------|----------|
| OpenAN Integration Testing Process and Framework | `docs/OpenAN Integration Testing Process and Framework.md` (§5.2, §6, §8, §10) |
| OpenAN Test Checklist | `docs/openan-test-checklist.md` |
| Feature handover issues | https://github.com/project-openan/integration-test/issues/16, /17, /18 |
| Requirement: HVS prompt templates | https://github.com/project-openan/a2a-t-sdk-python/issues/33 |
| Requirement: negotiation enhancement | https://github.com/project-openan/a2a-t-sdk-python/issues/34, https://github.com/project-openan/a2a-t-sdk-java/issues/81 |
| Requirement: Authorization-T | https://github.com/project-openan/a2a-t-sdk-python/issues/35, https://github.com/project-openan/a2a-t-sdk-java/issues/82 |
| Python SDK documentation | `a2a-t-sdk-python/docs/en/developer_guide.md`, `docs/en/API_Reference.md`, `README.md` |
| Java SDK documentation | `a2a-t-sdk-java/docs/en/developer_guide.md`, `docs/en/API_Reference.md`, `README.md`, `a2a-t-sample/README.zh-CN.md` |
| Bundled prompt templates | `a2a-t-sdk-python/src/a2a_t/prompt_resources/`, `a2a-t-sdk-java/a2a-t-resources/src/main/resources/prompt_resources/` |
| Case table field rules | `docs/templates/testcases-template-fields.md` |
| FIT/DFX scenario attribution criteria | `feature-level-test-cases-gen/references/FIT与DFX场景归属判据.md` (multi-language SDK interoperability is DFC) |
| Precedent for a two-language SDK plan | `docs/plans/26-winter/workflow-engine-sdk-test-plan.md` |

---

## 2. Objects Under Test

| Component | Repository | Version/Build | Test Layer | Notes |
|------|------|----------|----------|------|
| A2A-T SDK (Python) | `a2a-t-sdk-python` | `a2a-t-sdk` 1.2.1, `main` `f768f5d`, Python >= 3.12, `uv` | FIT (client and server role) + DFX | `A2ATClient(env_path=...)`, `A2ATServer(...)`; 23 facade APIs; the legacy negotiation API was removed in 1.2.0 |
| A2A-T SDK (Java) | `a2a-t-sdk-java` | `net.openan.a2a-t.sdk` 1.1.1, `main` `6f28698`, JDK 17, Maven | FIT (client and server role) + DFX | `new A2ATClient(Path envPath)`, `new A2ATServer(Path envPath)`; the same 23 facade APIs plus the legacy `startNegotiation` / `receiveNegotiation` / `continueNegotiation` |
| A2A transport, Python | `a2a-sdk` | `>=1.1.0,<2` (the sample pins 1.1.0) | FIT dependency | HTTP+JSON binding with SSE streaming (`create_rest_routes`, `ClientFactory`); used by the Python reference agent, client and samples |
| A2A transport, Java | `a2a-java` | `1.0.0.Beta1` | FIT dependency | REST transport (`Client.builder(agentCard).withTransport(RestTransport.class, ...)`); used by the Java reference agent, client and samples |
| Reference agents and clients | this repository, `e2e/a2a-t-sdk/support/a2at/` (package `a2at`) | built from the two SDK revisions above | FIT dependency | One agent and one client per language; they only forward between the A2A transport and the SDK facades and behave as a JSON scenario script tells them |
| Stub LLM | this repository, `e2e/a2a-t-sdk/support/a2at/stubllm.py` (Compose service `mock-llm`) | OpenAI-compatible HTTP service, standard library only | FIT and DFR dependency | Scripted structured responses selected by the JSON schema signature the SDK sends; also injects HTTP 5xx, timeouts and malformed bodies |
| Repository samples | `a2a-t-sdk-python/a2a-t-sample`, `a2a-t-sdk-java/a2a-t-sample` | same revisions | Smoke only | Python: fault-management (registry, server, client) and ran-energy-saving; Java: subscribe-incident, service-recovery, negotiation, authorization-policy and Task-T demos |

The module under test is the SDK pair. The transport stacks, the reference agents and the stub LLM are test dependencies and never appear in `Component Deps`; sample rows name `a2a-t-sdk-python` or `a2a-t-sdk-java` only to record which repository's sample ran.

---

## 3. Test Strategy

### 3.1 Test Layers

| Layer | Executor | Scope |
|------|--------|------|
| FIT | A2A-T SDK WG (test owner) | The SDK inside a host agent, over a real A2A REST binding, on both implementations |
| SIT | Integration Testing WG | The S1-S5 business loops and the `[SIT-a2at-protocol-*]` protocol track |

Framework §12 currently lists both SDK repositories as "UT, in-repo". The handover issues #16, #17 and #18 define a FIT scope and an `e2e/a2a-t-sdk/` landing zone; this plan implements that scope and does not change the framework table.

### 3.2 Test Types

Aligned with Framework §10:

- [x] Functional testing (negotiation loops, authorization exchange, template-driven Task-T and Notification-T, scenario recognition, slot constraints, prompt languages, custom template source)
- [x] Exception testing (business negatives: invalid context id, round over the limit, invalid policy operation type, unmatched scenario, slot constraint violations, input over the length limit)
- [x] A2A-T protocol testing (envelope conformance: extension URI, `templateUri`, `negotiationContext`; Negotiation-T template conformance for every type, performative and language; peer validation; client/server state alignment across a negotiation)
- [x] Compatibility testing (DFC: Java-Python message-contract and transport interoperability, runtime matrix, template catalogue parity). Dual-transport equivalence and protocol version compatibility stay in the specialized track.
- [x] Reliability/fault injection (DFR: LLM outage, timeout and malformed responses; bounded retries)
- [x] Security testing (DFNS: API key never logged with detail logging off, TLS verification fails closed, sample webhook token)
- [x] Diagnosability and testability (DFD: stable error codes and lifecycle log events; DFT: configuration change observable from outside, metrics and tracing hooks)
- [x] Performance testing (DFP: latency budget and memory stability of the LLM-free path)
- [ ] Stress/capacity testing (specialized track)
- [ ] Long-duration stability testing (specialized track)
- [ ] Deployment mode testing (the SDK is not deployed)

### 3.3 Test Method

- **Reference agents, real transport.** Each two-language case starts the Python stack and the Java stack (stub LLM, agent, client) and drives the client over `message:send` / `message:stream`. The agent exposes an AgentCard whose `capabilities.extensions` lists the A2A-T template URIs it supports. What the agent does at each step - which negotiation type to propose, at which round to accept, reject or abort, how the authorization decision table answers, when notifications are sent - comes from a JSON scenario script. The agent keeps an evidence log with every envelope it generated or validated.
- **Only forwarding in the host.** The reference agent calls the SDK facades for every generation and validation step and adds no logic of its own, so a failure points at the SDK. The shared golden fixtures (below) are the oracle, and the sample smoke rows are the cross-check against a host that the SDK authors wrote.
- **Deterministic LLM.** Executed on Python 1.2.1 (v0.3): Negotiation-T `from_data` generation makes no LLM call; Task-T / Notification-T / Authorization-T `generate_*_prompt_from_data_with_schema` makes one slot-extraction call; `from_text` generation makes one slot-extraction call; `generate_task_prompt(text)` makes one scenario-recognition and one slot-extraction call; every `validate_*` and `check_task_prompt` makes one semantic-validation call after its deterministic rule gate. The stub identifies the call by the property signature of the JSON schema the SDK sends as a system message and answers from a script keyed by call type, negotiation phase and type, extension and template. The two semantic validations are answered from the message under validation itself - the parameter value lines of the template sections, exactly as the SDK's own system prompt defines them - so peer validation returns whatever the generator supplied; slot extraction from text and scenario recognition use scripted answers for the text fixtures. No case uses a live model; a real endpoint is allowed for exploratory runs only.
- **Deterministic assertions.** Cases assert `templateUri`, the extension URI key, `negotiationContext` (`id`, `round`, `maxRounds`, `performative`), the required template sections and filled slots, error codes from the catalog, task states on the event stream, and the data returned by peer validation. No case asserts model-generated text.
- **Authorization decision table.** The reference agent applies a table owned by the test - low risk: approve automatically; medium risk: ask for approval and wait for it; high risk: deny. The table lives in the scenario script, never in the SDK configuration, and the plan records that this logic is business code.
- **Synchronization.** Every wait is a condition wait on the event stream or on the evidence log. No `sleep`-based synchronization, no shared mutable state between cases, no assertion-free steps.
- **Environment isolation.** The stub LLM and the agents listen on a dedicated port range (`A2AT_AGENT_PORT_BASE` 18080, `A2AT_MOCK_LLM_PORT` 18099) so that they cannot collide with registry-center (5000/5001), orchestration-center or the sample defaults. The repository samples keep the ports they hardcode (`run_demo.py`: 5001 and 8000; the webhook receiver: 9000): in compose mode they stay inside the Compose network, in process mode those three ports must be free on the loopback (recorded as a deviation in v0.3).

### 3.4 Automation Strategy

- 100% of P0/P1 cases automated and repeatable; the P2 rows are automated as well.
- Landing zone `e2e/a2a-t-sdk/`, pytest for orchestration and assertions. `support/a2at/` (import name `a2at`, distinct from the `utils` package of openan-installation) holds the stack controller, the Python reference agent and client on `a2a-sdk`, the harness CLI and checkers, the stub LLM and the sample drivers; `support/java/` will hold the Java reference agent (a Maven module on `a2a-java`, batch C); `support/compose/` holds the Compose files; `support/tools/` generates the golden files and the stub scripts and runs the static checks; `static/` holds the golden envelopes, the negotiation matrix, the fixtures, the scenario scripts and the stub LLM scripts; one `test_<topic>.py` per topic.
- The `stack` fixture is parametrized over `stack_name` = `python` and `java` (`pytest.param(..., marks=pytest.mark.python|java)`); rows whose behaviour is language-specific declare a single profile (`a2at.testing.PYTHON_ONLY`, `JAVA_ONLY`).
- Two run modes behind the same controller (`a2at.stack.Stack`). `process` (the default) runs the stub LLM, the agents, the CLI and the samples as local processes of an environment the suite builds itself (`support/a2at/bootstrap.py`): the two SDK repositories are cloned at the pinned revisions, the Python stack's virtual environment is created from the hash-pinned `support/requirements/python-stack.lock` with `a2a-t-sdk` installed from its checkout, and the Java SDK is built with Maven into a private repository - all under `e2e/.a2at-cache`, keyed by revision and lock content, so a CI job restores that directory and needs nothing else. `compose` keeps the same pieces as Docker Compose services for hosts that prefer containers. The host of the default mode needs Python 3.12+ and git (JDK 17+ and Maven for the Java rows); Docker is not required.
- Harness entry points named by the case table: the Compose services `mock-llm` (control endpoint `/__control`, request log `/__log`), `a2at-agent-python`, `a2at-agent-java` (batch C), `a2at-harness`, the `sample-py-*` services, and later `mock-llm-tls` and `otel-stub` (batch D); the commands `a2at-ref-client` (modes `stream`, `generate`, `validate`, `check`, `tamper`, `fetch`; `diagnose` and the `a2at-ref-bench` benchmark land with batch D), `a2at-ref-check` (`--golden`, `--json-equal`, `--headings-against`, `--interop`, `--catalog-diff`, `--secret`, `--same-image`), `a2at-wait` and `make -C e2e/a2a-t-sdk/support case-clean CASE=<case>-<stack>`; the agent endpoints `/validate`, `/check`, `/__config`, `/__approval`, `/__scenario`, `/__evidence`, `/__state` and, on the Java agent, `/legacy/negotiation/receive` and `/legacy/negotiation/continue`. The harness commands run inside `a2at-harness` on the Compose network and write to the case directory (`events.jsonl` holds the client's requests and the agent's events in order); `docker compose` and `make` run on the host.
- `execution` label layering: `smoke` carries the 13 P0 rows, `slow` carries the performance row, `full` carries everything else.
- Failure archive: the client event stream, the agent evidence log, the stub LLM request/response log, agent stdout/stderr and the scenario script, all under `EVIDENCE_DIR`.
- Coverage goal: at least 80% of the 23 facade APIs of each implementation are reached by at least one case.

---

## 4. Test Scenarios

Components: `py+java` = the row runs on both stacks; `java` / `py` = one stack; `py<->java` = cross-language.

| Scenario ID | Scenario Description | Components | Priority | Notes |
|---------|---------|----------|--------|-------|
| SCN-a2a-t-sdk-001 | Task-T request -> Information Negotiation propose -> client accepts -> task reaches its terminal state | py+java | P0 | Covers the propose/accept templates of `information-negotiation` |
| SCN-a2a-t-sdk-002 | Feasibility Negotiation loop with action `REQUEST_FEASIBILITY_EVALUATION`, then the `PROPOSE_ALTERNATIVE_ON_FAILURE` variant | py+java | P0 | Feasibility propose and ending contents |
| SCN-a2a-t-sdk-003 | Intent Clarification (`TARGET`) loop: clarification requested, intent confirmed, task proceeds | py+java | P0 | `request_for_clarification`, `confirmed_intent` |
| SCN-a2a-t-sdk-004 | The client rejects the proposal: the round ends, no task is created | py+java | P1 | Conclusion `Reject` on the shared accept-reject template |
| SCN-a2a-t-sdk-005 | Either side aborts with a termination reason | py+java | P1 | `Negotiation-T/common/abort/v1` |
| SCN-a2a-t-sdk-006 | Counter-proposals over several rounds: only a new propose advances `round`, `id` stays the same, acceptance at round N | py+java | P1 | Round accounting across messages |
| SCN-a2a-t-sdk-007 | A round beyond `maxRounds` and a non-UUID context id are refused by the rule gate | py+java | P1 | `negotiation.round_exceeded`, `negotiation.invalid_context_id` |
| SCN-a2a-t-sdk-008 | Unstructured text is turned into a conformant propose (`from_text`, stub LLM) | py+java | P1 | Extraction call and render |
| SCN-a2a-t-sdk-009 | Every Negotiation-T message conforms to its template: 3 types x propose / accept-reject / abort x en-US / zh-CN | py+java | P0 | Sections and slots against the golden fixtures |
| SCN-a2a-t-sdk-010 | The peer validates a generated message and gets back exactly the data the generator supplied | py+java | P0 | `validate_*_prompt_and_data_filling` |
| SCN-a2a-t-sdk-011 | Prompt text altered against its data fails peer validation with a stable error code | py+java | P1 | Semantic and rule validation |
| SCN-a2a-t-sdk-012 | One A2A message carrying both a Task-T and a Negotiation-T prompt is validated | py+java | P2 | Two extension keys in one `Message.metadata` |
| SCN-a2a-t-sdk-013 | The legacy Java negotiation state machine completes a round trip | java | P2 | `startNegotiation` / `continueNegotiation`; Python removed this API in 1.2.0 |
| SCN-a2a-t-sdk-014 | Authorization-T policy-management messages for add, modify, delete and query are generated and validated | py+java | P0 | `Authorization-T/authorization-policy-management/v1` |
| SCN-a2a-t-sdk-015 | A low-risk change is approved automatically and the requester completes | py+java | P0 | Decision table owned by the test |
| SCN-a2a-t-sdk-016 | A medium-risk change waits for a manual approval, is approved, and the requester completes | py+java | P1 | Input-required state between request and decision |
| SCN-a2a-t-sdk-017 | A high-risk change is denied and the requester stops with a denied outcome | py+java | P1 | No follow-up task after a denial |
| SCN-a2a-t-sdk-018 | A policy operation type outside add / modify / delete / query is rejected | py+java | P1 | Expected `content.value_not_allowed`; the row pins the code the SDK reports |
| SCN-a2a-t-sdk-019 | Authorization-T message generated from unstructured text (`from_text`, stub LLM) | py+java | P2 | |
| SCN-a2a-t-sdk-020 | Task-T `from_data` generation and server validation for every shipped Task-T template | py+java | P0 | Per-language template list from Appendix B |
| SCN-a2a-t-sdk-021 | `generate_task_prompt(text)` recognises the scenario and selects its template | py+java | P1 | Scenario recognition through the stub |
| SCN-a2a-t-sdk-022 | Text that matches no scenario is refused | py+java | P1 | `scenario.not_matched` |
| SCN-a2a-t-sdk-023 | Data violating a slot's schema is rejected and the slot is named | py+java | P1 | `slot.constraint_violated` and related codes |
| SCN-a2a-t-sdk-024 | A custom template supplied through `A2AT_PROMPT_SOURCE_TYPE=local_file` is used | py+java | P2 | Java falls back to the classpath for resources not overridden |
| SCN-a2a-t-sdk-025 | Input longer than `A2AT_INPUT_TEXT_MAX_CHARS` is refused | py+java | P2 | `input.text_too_long` |
| SCN-a2a-t-sdk-026 | The same data renders the `en-US` and the `zh-CN` template | py+java | P1 | `A2AT_LANGUAGE` |
| SCN-a2a-t-sdk-027 | An incident subscription is validated and the notifications carry Notification-T envelopes | py+java | P0 | `Notification-T/network-layer/subscribe-incident/v1` on `message:stream` |
| SCN-a2a-t-sdk-028 | Service-recovery sequence: the subscribed notifications arrive, then the task completes | py+java | P0 | `Notification-T/network-layer/service-recovery/v1` |
| SCN-a2a-t-sdk-029 | A subscription missing a required field is rejected | py+java | P1 | |
| SCN-a2a-t-sdk-030 | Python fault-management sample quick start (registry, server, client) | py | P1 | Documented commands; key observables |
| SCN-a2a-t-sdk-031 | Python ran-energy-saving demo: three negotiation kinds over SSE and over the webhook channel | py | P1 | `--scenario negotiation`, `--transport sse|webhook` |
| SCN-a2a-t-sdk-032 | Java subscribe-incident and service-recovery samples | java | P1 | Server and client sample mains |
| SCN-a2a-t-sdk-033 | Java negotiation and authorization-policy demos against the stub LLM | java | P2 | The negotiation demo asks for a real key; it is pointed at the stub |
| SCN-a2a-t-sdk-034 | Message-contract interoperability: envelopes generated by one SDK validate on the other, in both directions, for all four extensions | py<->java | P0 | Shared golden fixtures as the oracle |
| SCN-a2a-t-sdk-035 | Transport interoperability: Python client negotiates with the Java agent | py<->java | P0 | Real REST/SSE exchange |
| SCN-a2a-t-sdk-036 | Transport interoperability: Java client negotiates with the Python agent | py<->java | P0 | |
| SCN-a2a-t-sdk-037 | Runtime matrix: JDK 17 and 21, Python 3.12 and 3.13 | py+java | P1 | P0 closed loops only |
| SCN-a2a-t-sdk-038 | Template catalogue parity between the two SDKs | py<->java | P1 | Difference is evidence, not necessarily a defect |
| SCN-a2a-t-sdk-039 | With detail logging off, the LLM API key appears in no log line and no error | py+java | P1 | Stub records what it received; agent logs are scanned |
| SCN-a2a-t-sdk-040 | `A2AT_LLM_SSL_VERIFY=true` against an untrusted certificate fails closed | py+java | P2 | |
| SCN-a2a-t-sdk-041 | The Python sample's webhook receiver answers 401 to a missing or wrong token | py | P2 | `X-A2A-Notification-Token` |
| SCN-a2a-t-sdk-042 | A transient LLM failure is retried and the call then succeeds | py+java | P1 | `A2AT_LLM_MAX_ATTEMPTS` (default 3) |
| SCN-a2a-t-sdk-043 | A sustained LLM failure ends after the configured attempts with `llm.invocation_failed` | py+java | P1 | |
| SCN-a2a-t-sdk-044 | `A2AT_LLM_TIMEOUT_SECONDS` is honoured; the call fails instead of hanging | py+java | P1 | |
| SCN-a2a-t-sdk-045 | A malformed LLM response yields `llm.response_invalid` or `negotiation.content_extract_failed` after the retries | py+java | P1 | |
| SCN-a2a-t-sdk-046 | Rule-gate, template and slot failures report the same code and message on both SDKs | py+java | P1 | The two catalogs hold the same 42 codes |
| SCN-a2a-t-sdk-047 | Negotiation lifecycle log events appear on success and on failure | py+java | P2 | Java named events; Python `a2a_t.llm.call` logger |
| SCN-a2a-t-sdk-048 | Changing the prompt language or template source is observable on the next facade construction without a code change | py+java | P2 | External assertion through generated envelopes |
| SCN-a2a-t-sdk-049 | Metrics and tracing hooks export the negotiation round count | py | P2 | OTLP export to a collector stub; Java `main` has no metrics or tracing facility (SLF4J only), so the scenario runs on Python at the pinned revision |
| SCN-a2a-t-sdk-050 | `from_data` generation plus deterministic validation stay inside a latency budget and show no memory growth over repeated calls | py+java | P2 | Provisional budget: p95 <= 2 s per generate-and-validate pair on the reference host and no upward memory trend over 1,000 iterations; re-baselined when the row is authored |

---

## 5. Test Case Design

### 5.1 Numbering Rules

- FIT cases: `FIT-a2a-t-sdk-<topic>-<number>` with the topics `negotiation`, `authorization`, `task-template`, `notification` and `sample`.
- DFX cases: `DFX-a2a-t-sdk-<type>-<number>` with the types `compatibility`, `security`, `reliability`, `diagnosability`, `testability` and `performance`, in the same form the openan-installation table uses.
- Sequences start at `001` and are unique within a topic or type. One scenario of §4 maps to one case; a scenario is split only if its assertions belong to two different tables.

### 5.2 Priority Definitions

| Priority | Definition | Pass Rate Requirement |
|--------|------|-----------|
| P0 | A closed loop the release cannot ship without: the three negotiation types complete, every negotiation message conforms to its template, peer validation round-trips, Authorization-T messages validate and an approved request completes, every shipped Task-T template generates and validates, subscriptions deliver Notification-T messages, and the two SDKs interoperate at message and transport level | 100% (TRR entry and release gate) |
| P1 | Main functionality: reject, abort, multi-round and limit paths, `from_text` generation, tamper detection, the manual-approval and denial flows, scenario recognition and slot constraints, both prompt languages, sample quick starts, runtime matrix and catalogue parity, key confidentiality, bounded LLM retries, stable error codes | 100% |
| P2 | Business and design variants: mixed-extension messages, the legacy Java API, custom template source, input limit, webhook token, TLS verification, lifecycle log events, external observability of configuration and metrics, latency budget | >= 80% |

### 5.3 Label Dimensions

Every case carries the labels in code: `feature=a2a-t-sdk`, milestone `26-winter`, the case id, `components` (empty for this feature), `priority`, `execution` (`smoke` / `full` / `slow`) and the stack. The environment label lives in the case table (`environment:online`, v0.4: a host with network access and no cluster) because every case of this feature shares one environment. `skip` is allowed only with an issue link.

The case table adds these keys in `Notes`:

- `language_profile`: `python|java` for a row that runs on both stacks, `python` or `java` for a single stack (several values joined with `|` inside one key value, as the case-writing guide allows).
- `protocol_primitive`: `Task-T`, `Notification-T`, `Negotiation-T`, `Authorization-T`, or `none` for a row that asserts no message.
- `环境: online` and `执行策略: smoke|full|slow`, for CI filtering.
- `设计方法`, and `DFX type` on DFX rows.

### 5.4 Case Table

Cases are carried in one 16-column CSV archived next to this plan: `testcases-a2a-t-sdk.csv`. Field rules follow [Test Case Table Field Description](../../templates/testcases-template-fields.md).

The table was authored on this inventory and confirms it: 50 rows, one case per scenario of §4, P0 = 13, P1 = 25, P2 = 12. Case types in the archived table: Protocol Test 20, Exception Test 10, Functional Test 5, Compatibility Test 5, Security Test 3, Stability Test 4, Deployment Test 2, Performance Test 1. Languages: 43 rows run on both stacks, 4 on Python only, 3 on Java only. Execution: 13 `smoke`, 36 `full`, 1 `slow` (`performance-001`).

Case table status: authored with the case-generation skills, cross-checked for the FIT/DFX boundary (0 violations, 0 cross-table duplicates, 6 legitimate co-existences), case-reviewed in two rounds (round 1 passed on all must items with suggestions on executability, round 2 consumed every suggestion and passed).

Revision v0.2 (2026-11-28 case design): the case table confirmed the §4 and §5 inventory and corrected four statements of v0.1. SCN-a2a-t-sdk-049 runs on Python only, because Java `main` has no metrics or tracing facility. `performance-001` is labelled `slow`. The rule gate of the SDK applies to validation only, so `negotiation-007` sends the crafted accept envelopes verbatim instead of relying on generation-time checks. The repository samples do not exercise reject or abort and keep their tasks open (`working`), so the sample rows assert what the samples really print. Appendix B records the further facts the case design established.

Revision v0.3 (2026-11-30, batch A executed on the Python stack in process mode, a2a-t-sdk 1.2.1 / a2a-sdk 1.1.2 / Python 3.13): 12 of the 12 batch-A functions pass (the 10 FIT P0 rows on Python and `sample-001`, `sample-002`); the `Automated Test` column names the function of every automated row; `support/tools/static_check.py` audits collection and markers against this table. The execution corrected six statements of v0.2, and the table records the actual behaviour: (1) a feasibility propose renders exactly one of its three conditional sections - a confirm request combined with a section to evaluate, or with the infeasibility section, is refused at generation with `negotiation.invalid_input` - so the evaluation request of `negotiation-002` carries `## Under Evaluation Description` only; (2) `## Target Clarification Confirmation Request` excludes the question sections, so the round-1 propose of `negotiation-003` carries neither it nor the alignment section; (3) two of the four Task-T templates (`private-line-complaint`, `ipran-service-assurance`) have `task_object` and `task_context` as their only placeholders, the other sections being fixed text, so `task-template-001` compares the placeholder fields; (4) peer validation merges the rule-gate context `id`, `round`, `maxRounds` into the extracted data and carries no `performative` there (`negotiation-010`); (5) `from_data` generation of the Task-T, Notification-T and Authorization-T families makes one slot-extraction call, and `negotiation-009` no longer sets a stub script because Negotiation-T `from_data` generation makes none; (6) the fault-management sample's status texts travel in the status events and reach `client.log`, not `server.log` (`sample-001`). The case table wording of the CLI now matches the implemented commands (`a2at-ref-client stream ...`, the stub script `stub/<stack>/default.json`, `make -C e2e/a2a-t-sdk/support case-clean CASE=<case>-<stack>`).

Revision v0.4 (2026-12-01, prerequisites installed by the suite): the runner no longer expects a prepared host. `support/a2at/bootstrap.py` clones the two SDK repositories at the pinned revisions, creates the Python stack's environment from `support/requirements/python-stack.lock` (44 packages, sha256-pinned; `a2a-t-sdk` 1.2.1 is installed from its checkout) and builds the Java SDK with Maven into the cache; `process` is the default mode and Docker is only needed for the optional `compose` mode. The batch-A functions were rerun from that bootstrapped environment: 12 passed, 10 `java` items skipped; the first build took 271 s on the development machine (clone, 44 packages, SDK build), a cache hit 1 s. The case table drops its compose-only wording (the `docker compose` commands remain as the manual form for compose mode) and its `environment` label becomes `online`, the value the other packages use for a host with network access and no cluster; the batch C/D rows whose mechanics are still compose-specific (`sample-003`, `sample-004`, `compatibility-004`, `testability-001`, `testability-002`) are reworded when those batches are implemented. The Java part of the bootstrap is written to the same contracts and runs first in batch C.

| Topic / type | Rows | Case IDs | Priority mix | Runs on |
|---|---|---|---|---|
| `negotiation` | 13 | `-001` … `-013` | P0x5, P1x6, P2x2 | 12 rows both stacks, 1 row Java |
| `authorization` | 6 | `-001` … `-006` | P0x2, P1x3, P2x1 | both stacks |
| `task-template` | 7 | `-001` … `-007` | P0x1, P1x4, P2x2 | both stacks |
| `notification` | 3 | `-001` … `-003` | P0x2, P1x1 | both stacks |
| `sample` | 4 | `-001` … `-004` | P1x3, P2x1 | 2 rows Python, 2 rows Java |
| `compatibility` | 5 | `-001` … `-005` | P0x3, P1x2 | cross-language or both stacks |
| `security` | 3 | `-001` … `-003` | P1x1, P2x2 | both stacks, 1 row Python |
| `reliability` | 4 | `-001` … `-004` | P1x4 | both stacks |
| `diagnosability` | 2 | `-001` … `-002` | P1x1, P2x1 | both stacks |
| `testability` | 2 | `-001` … `-002` | P2x2 | both stacks |
| `performance` | 1 | `-001` | P2x1 | both stacks |
| **Total** | **50** | FIT 33 + DFX 17 | **P0=13, P1=25, P2=12** | |

Requirement coverage: every FIT row carries the requirement issue of its feature (`a2a-t-sdk-python#33`, `#34`, `#35` and their Java counterparts) and the matching handover issue (#16, #17, #18) in `Requirement Link`. DFX rows carry the handover issue of the feature they qualify.

### 5.5 Case Design Requirements

- Every case has numbered preconditions (environment and data state only, at most 6 items) and numbered steps whose last step is a cleanup with its own assertion (stacks stopped, scenario scripts and generated envelopes removed, evidence list contains only this case's files).
- Every checking step ends with `see result N`, and the numbered Expected Result item `N` states a machine-checkable assertion.
- Cases are independently repeatable: each case owns its scenario script, its data and its ports; no case depends on execution order.
- Session-level fixtures are read-only configuration only: the Compose project, the pinned SDK revisions and the stub LLM port.
- FIT rows assert the business result only. Where the same trigger also has a non-functional assertion (for example a rejected input and the log line it produces), the non-functional assertion is a DFX row and the two never repeat each other's focus.

---

## 6. Test Environment and Data

### 6.1 Environment Topology

| Item | Value |
|----|------|
| Deployment mode | `process` (default): the suite bootstraps its prerequisites into `e2e/.a2at-cache` and runs `mock-llm`, `a2at-agent-python`, `a2at-agent-java` (batch C), the harness CLI and the `sample-*` services as local processes. `docker-compose` (`A2AT_STACK_MODE=compose`) is the optional container form of the same project for hosts that prefer it |
| Host | One host with Python 3.12+ and git - a Linux CI runner or a developer's Windows or Linux machine; JDK 17+ and Maven for the Java rows; Docker and Compose v2 only for the optional compose mode. No Kubernetes cluster and no database |
| Runtimes | Python stack: the environment the suite builds from `support/requirements/python-stack.lock` with the interpreter running pytest (`a2a-t-sdk` built from `f768f5d`, `a2a-sdk` 1.1.2). Java stack: JDK 17, Maven, the SDK built from `6f28698`, `a2a-java 1.0.0.Beta1`. The runtime-matrix row runs both on Python 3.13 and JDK 21 through the same builder (`A2AT_BASE_PYTHON`, `A2AT_JAVA_HOME`) |
| Ports | The agents take consecutive ports from `A2AT_AGENT_PORT_BASE` (default 18080; the Java agent uses the next port); the stub LLM listens on `A2AT_MOCK_LLM_PORT` (default 18099), outside that block. Process mode takes free ports of the session unless the variables are set. The repository samples keep the ports they hardcode (5001, 8000, 9000): free ports on the loopback in process mode, inside the Compose network in compose mode |
| Environment provider | A2A-T SDK WG test owner; the Integration Testing WG provides the CI host |

If the release publishes `a2a-t-sdk` 1.2.1 to PyPI and `net.openan.a2a-t.sdk` 1.1.1 to Maven Central before FIT starts, the bootstrap installs the published artifacts instead of building from the revisions, and the report records the switch.

### 6.2 Dependent Services

| Dependency | Configuration | Notes |
|------|---------|------|
| LLM endpoint | `A2AT_LLM_PROVIDER=openai`, `A2AT_LLM_BASE_URL=http://mock-llm:<port>/v1`, `A2AT_LLM_MODEL=stub`, `A2AT_LLM_API_KEY=<fixed placeholder>` | Both SDKs refuse to construct a facade with a blank key, so the placeholder is mandatory and is not a secret |
| A2A transport | `a2a-sdk` (Python) and `a2a-java` (Java) at the versions in 6.1 | Resolved by the lock file of the Python environment (built once into `e2e/.a2at-cache`); part of the Java SDK's Maven build |
| Registry Center, Orchestration Center | Not required | The feature has no cluster dependency; the S1-S5 scenarios cover the business loops |
| External database | Not required | |

### 6.3 Test Data

- **Golden envelopes**: one expected `MetadataContent` per template, prompt language and sample data set, stored as JSON under `static/golden/`. `static/golden/negotiation/` holds 28 files (the 14 entries of `static/negotiation-matrix.json` in `en-US` and `zh-CN`), generated with the Python SDK by `support/tools/make_golden.py`, reviewed and frozen; the Java SDK must reproduce them byte for byte. Python's own `tests/resources/negotiation-cases/golden/` was the starting point for the content; the harness files are regenerated only by the tool and the diff is reviewed.
- **Negotiation scripts**: type x ending (accept, reject, abort) x number of rounds, as JSON scenario scripts for the reference agent.
- **Authorization decision table**: low -> approve, medium -> manual approval, high -> deny, plus one operation with an invalid type.
- **Slot data**: one valid and one invalid data set per template, built from the template's `slot.json` schema (`x-a2at-value-constraint`); the fixture data of a template names its placeholders only (v0.3: two Task-T templates have two placeholders). Each fixture directory of a peer-validation case carries an `expected.json` with the data the validator must return.
- **Stub LLM scripts**: per SDK, rules keyed by call type (slot extraction, scenario recognition, the negotiation content extractions, the two semantic validations), negotiation phase and type, extension and template, written by `support/tools/make_stub.py`. The happy-path script `default.json` answers the semantic validations from the message under validation; the failure scripts (`tampered`, `task-invalid`, `authz-invalid`, `notification-invalid`, `unmatched`, `wrong-types`) put the failure of their case in front of the default rules.
- **Text inputs**: one input per shipped scenario for recognition, one that matches no scenario, one longer than `A2AT_INPUT_TEXT_MAX_CHARS` (16384).

### 6.4 Environment Variables

The suite adds `A2AT_STACK_MODE` (`process`, the default, or `compose`), `A2AT_CACHE_DIR` (the suite's prerequisite cache, default `e2e/.a2at-cache`; a CI job restores it), `A2AT_BASE_PYTHON` (the interpreter that creates the Python environment; default the one running pytest, must be 3.12+), `A2AT_SDK_PYTHON_REF`, `A2AT_SDK_JAVA_REF` (git revisions of the two SDK repositories, defaulting to the pinned commits), `A2AT_SDK_PYTHON_URL` and `A2AT_SDK_JAVA_URL`, `A2AT_SDK_PYTHON_SRC` and `A2AT_SDK_JAVA_SRC` (existing checkouts that skip the clones), `A2AT_JAVA_HOME` (the JDK for the Maven runs), `A2AT_MOCK_LLM_PORT`, `A2AT_AGENT_PORT_BASE`, `A2AT_SAMPLE_REGISTRY_PORT` / `A2AT_SAMPLE_PORT` / `A2AT_SAMPLE_WEBHOOK_PORT` and `A2AT_LLM_API_KEY` (placeholder) to `e2e/.env.template`, documented in the README. No real key, IP or token is committed.

---

## 7. Entry and Exit Criteria

| Gate | Criteria | Source |
|------|------|------|
| TRR entry (into FIT) | Both SDK repositories build from the pinned revisions (`uv sync` in Python; `mvn -B clean verify -pl '!a2a-t-corpus'` in Java), the reference-agent stacks start, P0 case pass rate = 100%, P1 = 100%, P2 >= 80%, module-level UT coverage not decreasing | Framework §8.1 |
| FIT exit | Overall pass rate >= 95%, failed cases archived as issue + `skip-temporarily`, performance not lower than the previous version baseline (the first FIT run of this feature establishes the baseline), report reviewed by the Integration Testing WG | Framework §8.2 |
| SIT exit / release entry | SIT pass rate = 100% with no skips, 7x24h without P0/P1 failures, install/upgrade/rollback passed, no open P0 (P1 with workarounds), compatibility matrix passed | Framework §8.3 |

---

## 8. Defect Management

- Severity classification and SLA per Framework §9.1 (P0: 24h response / fix in current release; P1: 3 business days; P2: next release; P3: scheduled as needed).
- Routing: an SDK defect goes to the repository that produced it; a Java-Python divergence goes to both repositories with the DFC evidence attached; a defect in the reference agent or stub LLM is fixed in this repository and is not a product defect.
- A gap between a requirement and what the SDK ships (the Authorization-T risk-level enforcement, the missing fault-management templates) is not a code defect. It is raised with the A2A-T SDK WG as a handover-scope question, and the handover issue is updated with the answer.
- Failed cases are archived automatically as issues with the event stream, the evidence log, the stub LLM log and the scenario script attached.
- Fix PRs add a regression case to the owning repository's unit suite and rerun the full FIT set for this feature.

---

## 9. Schedule and Responsibilities

| Milestone | Date | Owner | Deliverable |
|------|------|--------|--------|
| Test plan review approved | 2026-12-02 | A2A-T SDK WG test owner | This plan merged into `docs/plans/26-winter/` |
| Case table, reference agents and automation completed | 2026-12-12 | A2A-T SDK WG test owner | `testcases-a2a-t-sdk.csv` + `e2e/a2a-t-sdk/` |
| TRR review | 2026-12-17 | A2A-T SDK WG maintainer (wangyonglong) and Integration Testing WG | TRR conclusion (Test Checklist Chapter 1) |
| FIT completed / report review | 2026-12-24 | A2A-T SDK WG test owner | Test report in `docs/reports/26-winter/` |

---

## 10. Risks and Mitigations

| Risk | Impact | Mitigation |
|------|---------|---------|
| Authorization-T risk-level enforcement is not implemented, while integration-test#18 describes it as the FIT scope and as finished | The tracking issue's scope cannot be verified as written | Cases follow the requirement issues' goals and the SDK boundary; the deviation is recorded in §1.2 and the WG confirms the wording at plan review |
| HVS template gaps: no OTN or core-network fault-management templates, and on `main` the Java SDK ships two Task-T templates fewer than Python | Some scenarios cannot be designed; cross-language fixtures do not line up | Cases cover the shipped templates only; interoperability fixtures use the templates both SDKs ship; the difference is recorded in Appendix B |
| Stub LLM scripts are coupled to each SDK's internal prompt format | An SDK prompt change breaks the scripts and the cases that depend on them | Scripts are recorded from the repository's prompt resources and versioned with the pinned revision; a format change fails the case instead of passing silently |
| The SDKs have no transport, so the reference agents are test code | A host defect can hide an SDK defect | The host only forwards; the golden fixtures are the oracle; the sample smoke rows cross-check against the SDK authors' own hosts |
| The two implementations are asymmetric (Java keeps the legacy negotiation API, Python removed it; 1.1.1 versus 1.2.1) | Some rows can run on one stack only | Those rows declare a single `language_profile`; the asymmetry itself is recorded as DFC evidence |
| The SIT specifications wait for a negotiation convergence contract (maximum rounds, timeout, terminal state names) | SIT cases stay blocked | The negotiation rows assert the SDK's actual contract (`DEFAULT_MAX_ROUNDS = 5`, the four performatives, the conclusions) and the result is handed to the SIT authors |
| Overlap with the specialized A2A-T protocol track | Duplicate or missing coverage | This plan's DFC rows stop at the SDK message contract, the reference-agent exchange and the runtime matrix; dual-transport equivalence, protocol version compatibility, large payloads and concurrent conflicts are left to the track |
| Neither repository states the TMF IG1453 version it targets | Conformance cannot be checked against the TMF text | Template conformance is asserted against the bundled templates and each repository's `tools/template_lint.py`, and the gap is reported |
| The Java `a2a-java` dependency is a beta (`1.0.0.Beta1`) | Transport API churn between builds | The version is pinned in the reference-agent build; an upgrade is a deliberate change with a full rerun |
| The suite installs its own prerequisites (clone, pip with a hash-pinned lock file, Maven) | The first run needs network access and takes minutes; a moved dependency or an unreachable registry fails the whole session before any case runs | Everything is cached under `e2e/.a2at-cache` and keyed by revision and lock content, so the cost is paid once per revision; the lock file is regenerated only deliberately (`pip-compile --generate-hashes`) and reviewed; a bootstrap failure is a session-setup error with the failing command in the message |
| `a2a-sdk` 1.1.2 serializes `Message.metadata` numbers as doubles (`negotiationContext.round: 1.0`) and does not echo the `A2A-Extensions` response header | A typed Java client may refuse the metadata of a Python agent; `negotiation-012` cannot assert the response header on the Python stack | Observed in batch A; `compatibility-003` (Java client against the Python agent, batch C) decides whether it is a defect; `negotiation-012` asserts the request header and the two extension keys when batch B lands |

---

## 11. Deliverables and Archive

| Deliverable | Archive Path |
|--------|---------|
| Test plan (this document) | `docs/plans/26-winter/a2a-t-sdk-test-plan.md` |
| Case table CSV | `docs/plans/26-winter/testcases-a2a-t-sdk.csv` |
| Test code | `e2e/a2a-t-sdk/` |
| Test report | `docs/reports/26-winter/` (template: [test-report-template.md](../../templates/test-report-template.md)) |

---

## Appendix

### A. Verified SDK surface referenced by this plan

Verified in the sources at the pinned revisions; the rows marked *executed* were reproduced by the batch-A harness on Python 1.2.1 (process mode).

| Concern | Python (`a2a_t`) | Java (`net.openan.a2at.sdk`) |
|---|---|---|
| Facades | `A2ATClient(*, env_path=None, logger=None)`, `A2ATServer(...)`; synchronous | `new A2ATClient(Path envPath)`, `new A2ATServer(Path envPath)` |
| Facade APIs | 23 in total: 12 negotiation methods on both facades (8 `generate_negotiation_*`, 4 `validate_*`), 7 client-only generation methods (`generate_task_prompt` and the three `generate_{task,auth,notification}_prompt_*` pairs), 4 server-only validation methods (`check_task_prompt` and the three `validate_{task,notification,auth}_prompt_and_data_filling`) | The same 23 method names in camelCase. The Java API reference lists 20 and omits the three abort methods, which exist on both facades |
| Legacy negotiation API | Removed in 1.2.0 | `startNegotiation`, `receiveNegotiation`, `continueNegotiation` on the client |
| Envelope | `MetadataContent` with the extension URI as key, `templateUri`, and `negotiationContext` `{id, round, maxRounds, performative}` on negotiation messages | Same keys and field names |
| Extension URIs | `https://projects.tmforum.org/a2aproject/telecommunication/extensions/{Task-T,Notification-T,Authorization-T,Negotiation-T}/v1` | Identical |
| Negotiation types | `INFORMATION`, `TARGET`, `FEASIBILITY`; actions `REQUEST_FEASIBILITY_EVALUATION`, `PROPOSE_ALTERNATIVE_ON_FAILURE`; conclusions `Accept`, `Reject`, `Abort` | Same literals; performatives `PROPOSE`, `ACCEPT`, `REJECT`, `ABORT` |
| Context limit | `DEFAULT_MAX_ROUNDS = 5` (`core/metadata.py`) | `DEFAULT_MAX_ROUNDS = 5` (`NegotiationContext.java`) |
| Negotiation template URIs | `Negotiation-T/{information,target,feasibility}-negotiation/{propose,accept-reject}/v1`, `Negotiation-T/common/abort/v1` | Identical |
| Error catalog | 42 codes under `template.*`, `slot.*`, `content.*`, `input.*`, `scenario.*`, `llm.*`, `negotiation.*`, `infra.*` | The same 42 codes |
| LLM | OpenAI-compatible only; `A2AT_LLM_PROVIDER`, `A2AT_LLM_MODEL`, `A2AT_LLM_API_KEY`, `A2AT_LLM_BASE_URL`; `A2AT_LLM_MAX_ATTEMPTS` (default 3), `A2AT_LLM_TIMEOUT_SECONDS`, `A2AT_LLM_SSL_VERIFY` | Same keys |
| LLM call sites | *executed*: Negotiation-T `from_data` generation makes no call; Task-T / Notification-T / Authorization-T `generate_*_prompt_from_data_with_schema` makes one slot-extraction call; `from_text` makes one slot-extraction call; `generate_task_prompt(text)` makes one scenario-recognition and one slot-extraction call; each `validate_*` and `check_task_prompt` makes one semantic-validation call after the rule gate | `from_text` extraction and the semantic validation step (source review; executed in batch C) |
| Generation by facade | *executed*: `A2ATServer` has the four Negotiation-T generations and no Task-T / Notification-T / Authorization-T generation; those seven methods exist on `A2ATClient` only, so the reference agent answers them through a client facade | To be executed in batch C |
| Performative of a generated message | *executed*: the generator takes the performative from the called method and ignores the performative carried in `NegotiationProposeData.context` (accept called with a `PROPOSE` context yields `ACCEPT`) | To be executed in batch C |
| Feasibility propose sections | *executed*: exactly one of `## Under Evaluation Description` (action `REQUEST_FEASIBILITY_EVALUATION`), `## Infeasible Evaluation Details and Proposal` (`PROPOSE_ALTERNATIVE_ON_FAILURE`) and `## Feasible Evaluation Confirmation Request` (evaluation action plus a non-blank confirm request) is rendered; a confirm request combined with either other section raises `NegotiationGenerationError` `negotiation.invalid_input` (`negotiation/content/confirm_request.py`, D14) | Same validation implemented twice in Java (`TargetProposeGenerator` / `FeasibilityProposeGenerator` and the from-text extractor) per the Python docstring; to be executed |
| Data returned by peer validation | *executed*: `FilledParamData.data` is the extracted content with the rule-gate context merged in (`id`, `round`, `maxRounds`; no `performative`); a `null` slot comes back `null` | To be executed in batch C |
| Task-T template placeholders | *executed*: `ran-energy-saving` and `ran-intelligent-backup-battery-endurance` carry six (`operation_type`, `task_description`, `task_object`, `task_target`, `task_context`, `expected_output`); `private-line-complaint` and `ipran-service-assurance` carry `task_object` and `task_context` only; `Task Type`, `Task Description`, `Task Target` and `Expected Output` are fixed text there. Data keys without a placeholder are not rendered and cannot be validated back | Same templates on `main` for the two it ships |
| Prompt configuration | `A2AT_LANGUAGE` (`en-US`, `zh-CN`), `A2AT_PROMPT_SOURCE_TYPE` (`packaged` or `local_file`), `A2AT_INPUT_TEXT_MAX_CHARS` (16384) | Same keys; source type `classpath` or `local_file` |

### B. Template inventory and delivery gaps recorded while authoring

| Family | Python `main` | Java `main` | Java `dev` |
|---|---|---|---|
| Task-T | `ran-energy-saving`, `private-line-complaint`, `ipran-service-assurance`, `ran-intelligent-backup-battery-endurance` | `ran-energy-saving`, `private-line-complaint` | the four Python templates plus `handoff-planning` |
| Notification-T | `subscribe-incident`, `service-recovery` | same | same |
| Authorization-T | `authorization-policy-management` | same | same |
| Negotiation-T | 7 templates, both languages | same | same |

1. **Authorization-T** has one template (add / modify / delete / query a policy) and no risk-level model, approval policy or enforcement point in either SDK, on `main` or `dev`. The requirement issues list the risk-level mapping as a No-Goal.
2. **Fault-management templates** for RAN, IP, OTN and core network, which integration-test#16 names, are not present as such; `ipran-service-assurance`, `subscribe-incident` and `service-recovery` are the closest. No case is written for a template that does not exist.
3. **Naming**: the requirement's "Intent Clarification Negotiation" is `TARGET` in the code and `target-negotiation` in the template URIs.
4. **Repository samples** use different wire conventions from each other (the Java samples use NL URIs and snake_case keys in places). Samples are therefore smoke-tested only; FIT asserts the canonical SDK envelope.
5. **`A2AT_PROMPT_COMPLIANCE_ENABLED`** is documented in both repositories but, according to the source review, not read by production code; no case asserts it.
6. **Client-side legacy negotiation in Java**: at the pinned revision `DefaultA2ATClientBuilder` registers no negotiation type for the client (`a2a-t-client/.../assembly/DefaultA2ATClientBuilder.java#L164-L172`), so a client-side `receiveNegotiation` reaches `NegotiationStateException("Unsupported negotiation type: ...")`, and no unit test covers it. This is established by reading the source and has not been reproduced; `negotiation-013` therefore covers the server-side path only, and the finding is to be filed as a defect.
7. **Rendering differs between the SDKs outside Negotiation-T.** Negotiation-T uses the same drop policy in both SDKs (slot sections render as `## Title` plus the value, blank slot sections are dropped, markers and `Requirement:` blocks are removed). For Task-T, Notification-T and Authorization-T prompts Python strips the ` (required)` / ` (optional)` markers while Java keeps them. The prompts are not byte-identical across languages there; `compatibility-001` records the difference and asserts that each SDK still validates the other's prompt.
8. **Multi-word content fields are named differently by the two facades**: Python returns `feasibility_summary`, `confirmed_intent`, `termination_reason`, Java `feasibilitySummary`, `confirmedIntent`, `terminationReason`. The prompts on the wire are not affected; the case table names both spellings where it asserts on extracted data.
9. **`scenario.not_matched` carries the stage `prompt_parse` on Python and `scenario` on Java**; `task-template-003` asserts the code only.
10. **`A2AT_PROMPT_SOURCE_TYPE=local_file` does not reach Negotiation-T in Python**: the negotiation service always uses the packaged resources (`src/a2a_t/negotiation/generation/builder.py#L129-L131`). `task-template-005` covers Task-T only.
11. **What the repository samples really do** (at the pinned revisions): the Python fault-management sample keeps the task in `working` and emits an incident artifact every 5 s; the Python ran-energy-saving negotiation demo always accepts, emits `submitted`, ten `working` updates and one artifact, and never reaches `completed`, and its reject branch is not implemented; the Java subscribe-incident sample emits an artifact every 10 s without completing; the Java negotiation demo is a single JVM, uses NL URIs and snake_case keys, and always accepts; the Java sample README cites `client.javaargs.txt` and `server.javaargs.txt`, which the pom does not generate. The sample rows assert exactly these behaviours.
12. **Retries and timeouts are uneven between the SDKs**: Python retries only `negotiation.content_extract_failed`, `llm.invocation_failed` and `llm.response_invalid` with no backoff, and makes scenario recognition, slot extraction and `check_task_prompt` without retries; Java retries the same three codes for from-text negotiation and any `llm.*` code in the validation pipelines, also without backoff. The reliability rows target the from-text negotiation path, where both SDKs retry.
13. **Retry accounting measured in batch A (Python, openai 3.60.0)**: `A2AT_LLM_MAX_ATTEMPTS` (3) bounds the SDK's attempts, not the wire requests. The SDK constructs its OpenAI client without `max_retries` (`llm/providers/openai.py`), so the client's default (`max_retries=2`, three HTTP tries) multiplies the SDK's attempts: one `validate_task_prompt_and_data_filling` against a stub that answers 500, 503 or 429 every time made 9 stub requests in about 5 s and then failed with `llm.invocation_failed` (`ContentValidationError` on the Task-T path, `NegotiationParamExtractionError` on the negotiation path); against HTTP 400 it made 3 (the client does not retry 4xx). The earlier `from_text` measurement of 3 requests used a fail-then-succeed fault, where the first request already succeeds on retry. `reliability-002` asserts the code and the termination; its Java counterpart is measured in batch D.
14. **`a2a-sdk` 1.1.2 REST binding** (executed): `Message.metadata` numbers are serialized as doubles (`round: 1.0`, `maxRounds: 5.0`) because the metadata is a protobuf `Struct`; the Python client reads them back as integral values. The REST server does not echo the `A2A-Extensions` response header; `negotiation-012` therefore asserts the request header and the two extension keys. Both facts are checked against the Java client in `compatibility-003`.
15. **The fault-management sample's status texts** (`Subscription accepted, starting Incident reporting task`, `Incident reporting task in progress`) travel in the status events: the client logs the `working` one as `[client] status-received`, the `submitted` text arrives empty on the client side, and `server.log` carries the stage lines (`prompt-validation`, `task-status`, `artifact-pushed`). The server keeps pushing an artifact every 5 s until it is stopped; `sample-001` stops it in its cleanup.
16. **The ran-energy-saving demo over the webhook channel** reports the propose as the reply to the first send (`[client] webhook-rpc-reply`) and the task, status and artifact events as pushes (`[client] webhook-event`); the reply to the second send repeats the initial task. `sample-002` reads the event sequence from both line kinds and ignores the repeated task.
17. **The negotiation semantic-validation prompt of an abort message** carries `Negotiation phase: abort` with the declared type `common`; the response must name the type `null` for the common abort template (the Python system prompt says so), and the stub does.
18. **The Python samples fix their ports**: `run_demo.py` hardcodes the registry on 5001 and the server on 8000 and writes its per-run `.env` and PID file under the system temp directory; the fault-management sample reads its ports from `.env`. The harness copies `a2a-t-sample` into the case directory with its own `.env` (process mode) or writes the `.env` at container start (`a2at.sample_env`, compose mode), so the SDK checkout is never modified.

### C. Test Checklist

- Test Checklist: `docs/openan-test-checklist.md`
- Framework document: `docs/OpenAN Integration Testing Process and Framework.md`
- Case table field rules: `docs/templates/testcases-template-fields.md`
