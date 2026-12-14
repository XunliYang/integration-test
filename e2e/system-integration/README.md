# System Integration Tests (cross-component scenarios)

This directory is the automated test package for the `26-winter` System Integration Testing scenarios of OpenAN (`e2e/system-integration/`, profile **pytest + httpx + a2a-sdk + a2a-t-sdk**), verifying five business scenarios extracted from the published OpenAN use cases on the components that actually realize them: Registry Center, Orchestration Center (backend, sample Host Agent and SPN workers), the workflow execution engine, the A2A-T SDK, openan-demo `mockagent` workers, and a test-owned **Mock LLM** that makes every LLM-dependent step deterministic.

> Scope boundary: cross-component business closed loops (SIT). Single-module contracts stay in `e2e/orchestration-center/`, `e2e/registry-center/` and `e2e/openan-installation/`; openan-demo is a test dependency, never an object under test; the package starts no product component.

Source case table: `docs/plans/26-winter/testcases-system-integration.csv` (37 cases, all `status:ready`, `Automatable=Yes`).
Design: `docs/plans/26-winter/sit-scenarios.md`, `docs/plans/26-winter/sit-specs/*.md`, `docs/plans/26-winter/system-integration-test-plan.md`. Terms: `docs/glossary.md`.

## Test scope

| Case ID | What it verifies | Type | Priority | Execution |
| --- | --- | --- | --- | --- |
| `SIT-spn-line-diagnosis-001` | Orchestration-driven single-city diagnosis completes without negotiation | System | P0 | smoke |
| `SIT-spn-line-diagnosis-002` | Orchestration-driven diagnosis completes after one accepted negotiation | System | P0 | smoke |
| `SIT-spn-line-diagnosis-003` | Direct invocation of the Host Agent completes without a center execution record | System | P0 | smoke |
| `SIT-spn-line-diagnosis-004` | Direct invocation and orchestration-driven execution reach the same worker and outcome | System | P1 | full |
| `SIT-spn-line-diagnosis-005` | PSOP declared for another host is rejected by both entry points | System | P1 | full |
| `SIT-spn-line-diagnosis-006` | Registered but unreachable worker fails the execution with a transport error | System | P1 | full |
| `SIT-spn-line-diagnosis-007` | Worker not registered fails before any request is sent | System | P1 | full |
| `SIT-spn-line-diagnosis-008` | Raw-intent dispatch lets the Host Agent recall the workflow itself | System | P1 | full |
| `SIT-spn-line-diagnosis-009` | Real LLM: single-city diagnosis completes (structure only) | System | P2 | slow, `llm=real` |
| `SIT-spn-line-full-process-001` | Parallel two-city diagnosis with accepted negotiation aggregates into one result | System | P0 | smoke |
| `SIT-spn-line-full-process-002` | Rejected negotiation fails City1 without affecting City2 | System | P1 | full |
| `SIT-spn-line-full-process-003` | Aborted negotiation fails the City1 task with `negotiation.aborted` | System | P1 | full |
| `SIT-spn-line-full-process-004` | ACCEPT that leaves the requested field unresolved fails on the worker | System | P1 | full |
| `SIT-spn-line-full-process-005` | One unreachable worker fails the execution and prevents aggregation | System | P1 | full |
| `SIT-spn-line-full-process-006` | Authorized City1 diagnosis pushes a successful recovery result to Notification-T subscribers | System | P0 | smoke |
| `SIT-spn-line-full-process-007` | Policy outside the whitelist yields a failed, unauthorized recovery result | System | P1 | full |
| `SIT-spn-line-full-process-008` | Bundled template imports without being persisted | System | P2 | full |
| `SIT-spn-line-full-process-009` | Real LLM: parallel diagnosis and aggregation complete (structure only) | System | P2 | slow, `llm=real` |
| `SIT-cross-domain-complaint-001` | Novel Intent is generated into a saved PSOP and executed | System | P0 | smoke |
| `SIT-cross-domain-complaint-002` | Generated PSOP is recalled by Intent and executed by the intent-driven entry | System | P0 | smoke |
| `SIT-cross-domain-complaint-003` | Intent with no matching workflow returns no match and executes nothing | System | P1 | full |
| `SIT-cross-domain-complaint-004` | Two generated workflows are recalled only by their own Intent | System | P1 | full |
| `SIT-cross-domain-complaint-005` | Generation referencing a skill outside the catalog is rejected | System | P1 | full |
| `SIT-cross-domain-complaint-006` | Direct invocation with an Intent only makes the Host Agent recall the workflow | System | P1 | full |
| `SIT-cross-domain-complaint-007` | Two concurrent novel Intents execute isolated workflows | System | P2 | full |
| `SIT-cross-domain-complaint-008` | Real LLM: generated PSOP validates and executes (structure only) | System | P2 | slow, `llm=real` |
| `SIT-complaint-handling-001` | Branch A closes autonomously with exactly its three workers | System | P0 | smoke |
| `SIT-complaint-handling-002` | Branch B closes autonomously with exactly its three workers | System | P0 | smoke |
| `SIT-complaint-handling-003` | Intent is generated into the branch workflow, recalled and executed | System | P0 | smoke |
| `SIT-complaint-handling-004` | Unresolved complaint routes to expert handoff carrying every upstream result | System | P1 | full |
| `SIT-complaint-handling-005` | Registered but unreachable worker fails the execution | System | P1 | full |
| `SIT-complaint-handling-006` | Worker not registered fails before any request is sent | System | P1 | full |
| `SIT-complaint-handling-007` | Concurrent complaints of both branches stay isolated | System | P2 | full |
| `SIT-intent-energy-saving-001` | Complete Task-T energy-saving request is validated and answered | System | P0 | smoke |
| `SIT-intent-energy-saving-002` | Missing target slot raises one proposal; accepted value completes the request | System | P0 | smoke |
| `SIT-intent-energy-saving-003` | Rejected proposal cancels the request without an answer | System | P1 | full |
| `SIT-intent-energy-saving-004` | Unanswered proposals stop after the agreed round limit | System | P1 | full |

### By test file

| File | Covered case IDs | Responsibility |
| --- | --- | --- |
| `test_spn_line_diagnosis.py` | `SIT-spn-line-diagnosis-001` … `009` | S1: single-city diagnosis through both entry points, negotiation on/off, host and worker faults |
| `test_spn_line_full_process.py` | `SIT-spn-line-full-process-001` … `009` | S2: two-city parallel workflow, every negotiation outcome, Authorization-T / Notification-T lifecycle, template import |
| `test_cross_domain_complaint.py` | `SIT-cross-domain-complaint-001` … `008` | S3: intent-to-PSOP generation, recall, intent-driven execution, recall on the Host Agent |
| `test_complaint_handling.py` | `SIT-complaint-handling-001` … `007` | S4: branch workflows with mockagent workers, closure vs. expert handoff, worker faults |
| `test_intent_energy_saving.py` | `SIT-intent-energy-saving-001` … `004` | S5: Task-T `ran-energy-saving` request and Negotiation-T with the mockagent RAN worker |
| `utils/mock_llm/server.py` | - | The Mock LLM (standalone process started by the environment, never by pytest) |

Each test function's docstring first line carries the stripped case ID (e.g. `SIT-spn-line-diagnosis-001: ...`), so a failure traces back to the CSV row.

## Directory structure

```text
e2e/system-integration/
├── README.md                     # this file (orchestration doc)
├── requirements.txt              # test-process dependencies (pytest, httpx, a2a-sdk, a2a-t-sdk)
├── conftest.py                   # env load, marker registration, LLM-mode selection, session clients, cleanup sweeper
├── utils/
│   ├── __init__.py
│   ├── env.py                    # e2e/.env loading + typed accessors (SIT variables only)
│   ├── sse.py                    # SSE frame parser (data:-only frames, comment heartbeats, terminal detection)
│   ├── center.py                 # Orchestration Center client: login/token, workflows, templates, execute/dispatch (SSE), records, agent-cards, generate/search/retrieve
│   ├── registry.py               # Registry Center client: list/get/register/delete cards
│   ├── a2a.py                    # A2A client (a2a-sdk ClientFactory, HTTP+JSON, TLS toggle): card fetch, message:stream, event collector
│   ├── a2at.py                   # a2a-t SDK helpers (client pointed at the Mock LLM): Task-T / Authorization-T / Notification-T / Negotiation-T content builders
│   ├── mock_llm.py               # Mock LLM control-API client (overrides, captured requests, health)
│   └── mock_llm/
│       ├── __init__.py           # `python -m utils.mock_llm` entry point
│       └── server.py             # stdlib http.server; routing rules; /_control API; request capture
├── fixtures/
│   ├── psops/                    # PSOP templates: single-city A/B, two-city, branch A/B/A', declared-host, unreachable-worker variants
│   ├── mockagent_agents/         # agents-directory override for S5 (energy-saving-stub with llm -> Mock LLM) + unreachable card template
│   └── mock_rules/               # Mock LLM rule tables (generation, retrieval, negotiation outcomes)
└── test_<scenario>.py            # one file per scenario
```

## The Mock LLM

No OpenAN component has a mock LLM mode. The Mock LLM is a Python-standard-library HTTP service that speaks the OpenAI API (`POST /v1/chat/completions`) and answers each request with a scripted response, routed by the **content** of the request:

1. **Overrides** installed by a case through the control API win first (first rule whose substrings all occur in the request body);
2. Otherwise the request is classified:
   - *A2A-T structured calls* (two leading `system` messages, `response_format=json_object`) by the output schema in `messages[1]`: scenario recognition (`matched`), slot extraction (`slots`/`slot_errors`: echoes the input data), semantic validation (`passed`: true), content validation (`semantic_verdict`/`errors`/`params`: parses the Task-T / Authorization-T / Notification-T prompt sections; a blank section is reported as `content.param_missing`, which is what makes the worker propose), negotiation validation (`negotiation_type`: returns the items listed in the proposal);
   - *Center chat calls* (single `user` message) by prompt markers: workflow retrieval (`select the top ... PSOP workflow(s)` -> the JSON array of names from the case's retrieval table, default `[]`), PSOP generation (`Generate a PSOP workflow from the supplied user intent` -> the PSOP template of the case's generation table with skill tokens resolved from the catalog in the prompt), edge routing (`workflow edge-condition evaluator` -> `true` only when the condition carries `route=allow`), SelfLoop aggregation and the worker diagnosis prompt (fixed strings; the request is captured so a case can assert the context it carried), the mockagent simulator call (refused with 500 so the stub data path is used; it is recognised by the frame of the mockagent `build_simulator_prompt` - `# Role` ... `# Output Requirements` - not by the word "simulator", which the sample agents' own diagnosis prompts also carry);
   - anything else -> HTTP 424, so an unmocked call fails loudly instead of silently.

Control API (test-facing):

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/_control/health` | `{"ok": true, "requests": <captured count>}` |
| `PUT` | `/_control/overrides` | replaces all rules: `{"overrides": [{"match": ["substr", ...], "status": 200, "body": <object or string>}], "retrieval": {"<intent substring>": ["<PSOP name>"]}, "generation": {"<intent substring>": "<PSOP template name>"}}` |
| `DELETE` | `/_control/overrides` | clears every rule |
| `GET` | `/_control/requests?limit=` | captured requests (`method`, `path`, `body`) in arrival order |
| `DELETE` | `/_control/requests` | clears the capture |

The Mock LLM must be running before the components start (they read their LLM configuration at start-up), so it is **not** a pytest fixture: start it from this directory with `python -m utils.mock_llm --host 127.0.0.1 --port 9100`.

## Environment bring-up (environment-provided stack)

The package consumes endpoints; it never starts a product component. All URLs are loopback; the sample and mockagent cards advertise `127.0.0.1`, so every component must share the host. Use Python 3.12 for every component (`uv python install 3.12`); the exact keys below follow `openan-demo/mockagent/scripts/deploy_scenario_portal.py`, the project's own registry + center bring-up.

### Linux quick start

`start_sit_stack.sh` in this directory automates the same bring-up on Linux. `PROJECTS_ROOT` (the directory that holds the three sibling checkouts) is detected when it is unset: the parent directory of this repository, then `$HOME`, then `$HOME/openan`, the first one that holds them.

```bash
cd ~/integration-test
# export PROJECTS_ROOT="<dir>"   # 仅当三个组件仓库不在上述位置时才需要

bash e2e/system-integration/start_sit_stack.sh configure
bash e2e/system-integration/start_sit_stack.sh start
bash e2e/system-integration/start_sit_stack.sh status
bash e2e/system-integration/start_sit_stack.sh test smoke
```

`configure` is a one-time step: it creates the venvs, writes the registry/center lab config and `e2e/.env` (rewritten files leave a `*.sit.bak`), generates the sample-agent certificate non-interactively and prepares the mockagent agents. `start` brings the five processes up in dependency order, with logs and pid files under `$PROJECTS_ROOT/.sit-run/`; `stop` stops them and `logs` tails them. The steps below are the equivalent manual bring-up on Windows with PowerShell.

0. **Checkouts** - clone side by side under one short root without spaces, next to this repository:

   ```powershell
   mkdir C:\openan; cd C:\openan
   git clone https://github.com/project-openan/registry-center.git
   git clone https://github.com/project-openan/orchestration-center.git
   git clone https://github.com/project-openan/openan-demo.git
   # integration-test (this repository) is checked out wherever your worktree lives, e.g. C:\openan\integration-test
   ```

1. **Mock LLM** (from this directory, any Python >= 3.10):

   ```powershell
   cd <integration-test>\e2e\system-integration
   python -m venv .venv-mock; .\.venv-mock\Scripts\pip install -r requirements.txt
   .\.venv-mock\Scripts\python -m utils.mock_llm --host 127.0.0.1 --port 9100
   ```

2. **Registry Center** - lab mode: HTTP, card signature validation off (the sample and mockagent cards are local unsigned cards):

   ```powershell
   cd C:\openan\registry-center
   uv venv --python 3.12 .venv; .\.venv\Scripts\pip install -r requirements.txt
   .\.venv\Scripts\python -m agent_registry.init                      # creates the data directory
   notepad etc\conf\server.conf   # IP=127.0.0.  PORT=5000  enable_https=false  verify_client=false  signature_validation_enabled=false  agent_approval_enabled=false
   .\.venv\Scripts\python -m agent_registry.start                     # http://127.0.0.1:5000
   ```

   No bearer token is needed in this mode (`REGISTRY_ACCESS_TOKEN` stays empty); set one only if your registry enforces `owner.identity.mode=token`.

3. **Orchestration Center** (backend + sample Host Agent + SPN workers):

   ```powershell
   cd C:\openan\orchestration-center
   uv venv --python 3.12 .venv; .\.venv\Scripts\pip install -r requirements.txt   # a2a-t-sdk 1.2.x and workflow-exec-engine 0.1.2 are on PyPI
   copy etc\conf\server.conf.example etc\conf\server.conf
   copy etc\config\models.yaml.example etc\config\models.yaml
   copy .env.example .env
   .\.venv\Scripts\python -m generate_selfsign_cert etc/ssl serverAuth --plain-key   # the sample cards are https
   .\.venv\Scripts\python -c "import hashlib;print(hashlib.sha256(b'Admin@12345').hexdigest())"
   notepad etc\conf\server.conf   # access_password=<the hex>  enable_https=false  client_verify_server=false  persistence_mode=file  deployment_mode=single  agent_registry_url=http://127.0.0.1:5000
   notepad etc\config\models.yaml  # chat: provider openai_compatible, url http://127.0.0.1:9100/v1/chat/completions, api_key_env LLM_CHAT_API_KEY, verify_ssl false
   notepad .env                    # LLM_CHAT_API_KEY=mock-key  A2AT_LLM_PROVIDER=openai  A2AT_LLM_MODEL=mock  A2AT_LLM_API_KEY=mock-key  A2AT_LLM_BASE_URL=http://127.0.0.1:9100/v1  A2AT_LANGUAGE=zh-CN  HOST_ORCHESTRATION_URL=http://127.0.0.1:5001  HOST_ORCHESTRATION_USERNAME=admin  HOST_ORCHESTRATION_PASSWORD=Admin@12345
   .\.venv\Scripts\python -m orchestrate.start          # terminal 1: http://127.0.0.1:5001
   .\.venv\Scripts\python -m samples.start_agents_server # terminal 2: Host Agent https://127.0.0.1:8904, SPN City1 :26335/a2a/json, City2 :26336/a2a/json; registers every card
   ```

4. **mockagent workers** (`openan-demo/mockagent`):

   ```powershell
   cd C:\openan\openan-demo\mockagent
   uv sync
   mkdir C:\openan\sit-agents; copy-item -Recurse agents\* C:\openan\sit-agents\
   copy <integration-test>\e2e\system-integration\fixtures\mockagent_agents\energy-saving-stub\agent.json C:\openan\sit-agents\energy-saving-stub\agent.json   # S5: LLM -> Mock LLM
   $env:MOCK_AGENT_AGENTS_DIR = "C:\openan\sit-agents"; $env:MOCK_AGENT_REGISTRY_URL = "http://127.0.0.1:5000"; $env:MOCK_AGENT_LLM_API_KEY = "mock-key"
   uv run python -m mockagent_engine.gateway --port 9300 --agents service-assurance-stub,fault-diagnosis-stub,livestream-stub,wireless-domain-stub,energy-saving-stub   # terminal 3
   uv run python tools\register_mockagents.py --registry-url http://127.0.0.1:5000 --agents-dir C:\openan\sit-agents
   ```

5. **Test environment**:

   ```powershell
   cd <integration-test>
   copy e2e\.env.template e2e\.env      # then fill: REGISTRY_CENTER_URL=http://127.0.0.1:5000, REGISTRY_ACCESS_TOKEN= (empty), ORCHESTRATION_CENTER_URL=http://127.0.0.1:5001, ORCH_ACCESS_PASSWORD=Admin@12345, MOCK_LLM_URL=http://127.0.0.1:9100, SIT_LLM_MODE=mock, AGENTS_VERIFY_TLS=false, MOCKAGENT_GATEWAY_URL=http://127.0.0.1:9300
   uv venv --python 3.12 .venv-sit; .\.venv-sit\Scripts\pip install -r e2e\system-integration\requirements.txt
   cd e2e
   ..\.venv-sit\Scripts\pytest system-integration\ -m smoke -v
   ```

Readiness is probed by the session fixtures (center login, registry listing, Mock LLM health, gateway health); a failed probe skips the suite with the endpoint's error instead of fabricating a deployment.

## fixtures / test data

All mutable fixtures are created at runtime and deleted by each case's cleanup step; nothing with credentials is committed.

1. **PSOPs** (`fixtures/psops/*.json`): loaded and saved through `POST /rest/v1/orchestrate/workflows` under a unique name per case (`sit-<slug>-<case>-<run id>`); deleted in teardown with a 404 re-check. The two-city PSOP is imported from the center's bundled template in S2-008 and otherwise built from the fixture.
2. **Intents**: fixed marker strings with a per-run suffix (`sit-<run id>-<case>`), so the Mock LLM retrieval and generation tables of one case can never match another case's Intent.
3. **Mock LLM rules**: `fixtures/mock_rules/*.json` hold the outcome rules (unknown requested item -> REJECT; invalid negotiation validation -> ABORT; ACCEPT validation without the requested field -> worker-side failure); a case installs them with `PUT /_control/overrides` and clears them with `DELETE /_control/overrides` in teardown.
4. **Registry cards**: the test registers `SPN Domain Agent City9` / `mockagent_unreachable-stub` (closed loopback port) for the unreachable-worker cases and deregisters them; the sample and mockagent baseline cards are read-only.
5. **A2A-T content**: Task-T, Authorization-T and Notification-T requests are generated with the a2a-t SDK (`generate_*_prompt_from_data_with_schema`, slot extraction answered by the Mock LLM); Negotiation-T replies with the deterministic `generate_negotiation_*_prompt_from_data`.
6. **Login state**: one center Bearer token per session (read-only).

## Environment variables

All loaded from the repo-root `e2e/.env` (copy `e2e/.env.template`; **never commit `.env`**; new variables are synced to the template and registered here):

```bash
# Registry Center under test (lab stack: HTTP on 5000, no token; REGISTRY_VERIFY_TLS only matters for an HTTPS registry)
REGISTRY_CENTER_URL=http://127.0.0.1:5000
REGISTRY_ACCESS_TOKEN=
REGISTRY_VERIFY_TLS=false
# Orchestration Center under test (backend; file-mode admin password)
ORCHESTRATION_CENTER_URL=http://127.0.0.1:5001
ORCH_ACCESS_PASSWORD=
# Mock LLM (test-owned) and the LLM mode selector
MOCK_LLM_URL=http://127.0.0.1:9100
SIT_LLM_MODE=mock
# TLS verification for the sample agents' self-signed certificates
AGENTS_VERIFY_TLS=false
# mockagent gateway (S4 / S5 workers)
MOCKAGENT_GATEWAY_URL=http://127.0.0.1:9300
# Failure evidence
EVIDENCE_DIR=evidence
```

| Variable | Purpose | Default behavior |
| --- | --- | --- |
| `REGISTRY_CENTER_URL` | Card discovery for the Host Agent, SPN workers and mockagent cards; card registration in fault cases | Suite skips (`REGISTRY_CENTER_URL is not set`) |
| `REGISTRY_ACCESS_TOKEN` | Bearer token for `/rest/v1/registry-center/*`; optional - the lab stack runs the registry in HTTP mode without a token | empty = no Authorization header |
| `REGISTRY_VERIFY_TLS` | `false` accepts the registry's self-signed certificate | `false` |
| `ORCHESTRATION_CENTER_URL` | Center base URL for every internal and external API step | Suite skips when unset |
| `ORCH_ACCESS_PASSWORD` | `admin` password for `POST /rest/v1/orchestrate/auth/login` and `POST /api/v1/auth/token` | Suite skips when empty; login failure skips with the server's message |
| `MOCK_LLM_URL` | Mock LLM base URL; the control API is `<MOCK_LLM_URL>/_control/*` | Mock-LLM cases skip when unset; `GET /_control/health` must answer `ok` |
| `SIT_LLM_MODE` | `mock` runs the 34 Mock LLM cases and deselects the 3 `llm=real` cases; `real` runs only those 3 | `mock` |
| `AGENTS_VERIFY_TLS` | `false` accepts the sample agents' self-signed certificates | `false` |
| `MOCKAGENT_GATEWAY_URL` | S4 / S5 readiness (`GET /health` lists the instances) and the S5 worker endpoint | S4 / S5 skip when unset |
| `EVIDENCE_DIR` | Failure evidence (frame lists, records, Mock LLM captures) | `evidence` |

## Cross-component topology

| Service | Source | Startup method | Port |
| --- | --- | --- | --- |
| Mock LLM | this package | `python -m utils.mock_llm --port 9100` | 9100 |
| registry-center | `project-openan/registry-center` | `python -m agent_registry.start` | 5000 |
| orchestration-center backend | `project-openan/orchestration-center` | `python -m orchestrate.start` | 5001 |
| Host Agent + SPN workers | `orchestration-center/samples` | `python -m samples.start_agents_server` | 8904 / 26335 / 26336 (HTTPS) |
| mockagent gateway | `project-openan/openan-demo` (`mockagent`) | `python -m mockagent_engine.gateway --port 9300 --agents ...` | 9300 (HTTP) |

Startup order and readiness: Mock LLM -> registry -> center -> sample agents (they register their cards in the registry) -> mockagent gateway + `register_mockagents.py` -> the test suite. The Host Agent resolves worker cards from the registry at execution time, so a worker card that is registered but not running is exactly the "unreachable worker" fault.

## Suite lifecycle

Setup phase:

1. `sit_env` (session, autouse): loads `e2e/.env`, validates `ORCHESTRATION_CENTER_URL` / `REGISTRY_CENTER_URL`, skips otherwise.
2. `llm_mode` (session): reads `SIT_LLM_MODE`; cases marked `llm_real` are deselected in `mock` mode and vice versa (reported as "not selected", never as a gate skip).
3. `center` (session): login -> Bearer token (`POST /api/v1/auth/token`); read-only.
4. `registry` (session): card listing; read-only.
5. `mock_llm` (session): `GET /_control/health`; read-only.
6. Per case: install Mock LLM rules -> create PSOP / register card -> execute -> assert -> cleanup.

Teardown phase (per case, in `finally`, with a `CleanupPlan` that sweeps on the failure path):

- `DELETE /_control/overrides` and `DELETE /_control/requests` (asserted empty);
- `DELETE /rest/v1/orchestrate/workflows/{id}` for every test PSOP (re-query 404);
- deregister test-owned cards (registry detail GET returns an empty `agentCards` list);
- S2-007 re-sends the whitelist Authorization-T policy and asserts the worker answers `COMPLETED`.

Polling: SSE streams are consumed to their terminal frame (`complete`, `error`, `cancelled`, `close`); execution records are polled with a bounded interval after the stream closes (the record is persisted in the center's `finally`); Notification-T pushes are read from the test's own subscription with an explicit bound. No wall-clock value is asserted.

## Running

Run from `e2e/`, **this package only per pytest invocation** (its `utils` package must not collide with another feature package's `utils`):

```bash
pytest system-integration/ -v                          # every case selected by SIT_LLM_MODE
pytest system-integration/ -m smoke                    # the 12 smoke cases (daily gate)
pytest system-integration/ -m "not slow"               # local self-check (Mock LLM cases, smoke + full)
pytest system-integration/test_spn_line_diagnosis.py -v
pytest system-integration/ -k spn_line_diagnosis_001    # single case by docstring
pytest system-integration/ -m P0                       # priority filter
```

Serial execution only (no `pytest-xdist`): Mock LLM rules and captures are process-wide and S2-007 mutates a worker policy. Minimal validation before delivery: `pytest system-integration/ --collect-only -q` (37 cases discovered).

## Labels

Every case carries (strict markers, registered in `conftest.py`):

| Dimension | Marker | Source |
| --- | --- | --- |
| feature | `system-integration` | module `pytestmark` |
| milestone | `26-winter` | module `pytestmark` |
| Case ID | `SIT-<slug>-<n>` | per test function, registered in `conftest.py::CASE_IDS` |
| environment | `online` | module `pytestmark` |
| components | per row's Component Deps (`orchestration-center`, `registry-center`, `workflow-exec-engine`, `a2a-t-sdk`, `mockagent`) | per test function |
| priority | `P0` / `P1` / `P2` | per test function |
| execution | `smoke` / `full` / `slow` | per test function |
| llm | `llm_real` on the three real-LLM variants | per test function |

## Known limitations

1. **Environment-provided services**: the package installs and starts nothing; a missing endpoint skips the affected suite with an explicit reason.
2. **Sample-agent fixture behaviour**: S1 / S2 / S4 assert behaviour of the orchestration-center sample agents (step names `diagnosis_city1` / `diagnosis_city2`, the blanked `任务对象` of City1, the recovery whitelist, the recovery-result push). A change in the samples updates the specification and the case together.
3. **mockagent loopback cards**: the static mockagent cards advertise `http://127.0.0.1:9300/agents/<id>`; cross-host runs need the gateway's `--public-url-base` and re-registered cards.
4. **Execution-record correlation**: the center does not emit its `execution_id` in success frames; cases locate records by their own unique `psop_id`.
5. **Real-LLM variants** depend on the environment's real LLM configuration; they are non-gating and assert structure only.
6. **Negotiation answers to the mockagent worker** are sent the way mockagent expects them: the client re-sends the Task-T request on the same task with the carried `negotiationContext` (performative `ACCEPT`); REJECT travels as a Negotiation-T message. The sample SPN workers instead receive the Host Agent's ACCEPT / REJECT / ABORT content, which the engine sends.
7. **Not exercised by the samples**: the engine's negotiation exchange budget cannot be exhausted on the SPN sample path (the worker never proposes twice after an ACCEPT), so that outcome is covered only with the mockagent worker (S5-004).

## What was verified before delivery

- `pytest e2e/system-integration/ --collect-only -q` discovers all 37 cases; without `e2e/.env` every case skips with an explicit reason (no error).
- The Mock LLM was exercised against the installed `a2a-t-sdk` 1.2.1 (`a2a-sdk` 1.4.0): slot extraction from the samples' `from_data_with_schema` calls, content validation of the City1 / City2 Task-T prompts (blanked `任务对象` reported as `content.param_missing`), propose and accept validation (items and the resolved `任务对象`), Authorization-T / Notification-T validation, and the `ran-energy-saving` compliance check with a blank `任务目标` - each answered the way the SDK's callers (sample Host Agent, SPN workers, mockagent) consume it.
- The Mock LLM control API and every routing branch (overrides first, retrieval, generation with catalog tokens, routing, SelfLoop, simulator refusal, HTTP 424 for unmocked prompts) were exercised over HTTP.
- The cases themselves have not been run against a live stack in this change: the bring-up above is the supported procedure, and the first live run is tracked in #34.
