# a2a-t-sdk E2E Tests

Automated tests for the A2A-T SDK feature (`a2a-t-sdk`) of the `26-winter` milestone: negotiation enhancement, Authorization-T and the High-Value Scenario prompt templates, verified on both implementations - `a2a-t-sdk-python` 1.2.1 and `a2a-t-sdk-java` 1.1.1. The package is pytest-based like the rest of `e2e/`.

> Boundary: the S1-S5 business loops (System Integration Test) and the specialized A2A-T protocol track (`[SIT-a2at-protocol-*]`) are out of scope, as are the module repositories' unit tests. The package covers the FIT scope of the handover issues integration-test#16, #17 and #18 plus the DFX checks.

Plan and case table: `docs/plans/26-winter/a2a-t-sdk-test-plan.md` and `docs/plans/26-winter/testcases-a2a-t-sdk.csv` (50 cases).

## Test Scope

The `Status` column records the last real run of the row; `batch` names the implementation batch that delivers the automation (see Implementation Batches).

### FIT - negotiation (13)

| Case | Verified | Stack | Batch | Status |
| --- | --- | --- | --- | --- |
| `FIT-a2a-t-sdk-negotiation-001` | Information negotiation loop completes with an accepted propose | both | A | passed on Python (process mode) |
| `FIT-a2a-t-sdk-negotiation-002` | Feasibility negotiation loop for both actions | both | A | passed on Python (process mode) |
| `FIT-a2a-t-sdk-negotiation-003` | Target negotiation loop with a confirmed intent | both | A | passed on Python (process mode) |
| `FIT-a2a-t-sdk-negotiation-004` | Client reject ends the round without creating a task | both | B | pending |
| `FIT-a2a-t-sdk-negotiation-005` | Abort by either side carries the termination reason | both | B | pending |
| `FIT-a2a-t-sdk-negotiation-006` | Counter-proposals advance the round, acceptance stays in the context | both | B | pending |
| `FIT-a2a-t-sdk-negotiation-007` | Rule gate refuses a non-UUID context id and a round beyond `maxRounds` | both | B | pending |
| `FIT-a2a-t-sdk-negotiation-008` | Unstructured text is turned into a conformant propose | both | B | pending |
| `FIT-a2a-t-sdk-negotiation-009` | Every Negotiation-T message conforms to its template in both prompt languages | both | A | passed on Python (process mode) |
| `FIT-a2a-t-sdk-negotiation-010` | Peer validation returns the data the generator supplied | both | A | passed on Python (process mode) |
| `FIT-a2a-t-sdk-negotiation-011` | Altered prompt text fails peer validation | both | B | pending |
| `FIT-a2a-t-sdk-negotiation-012` | One message carrying Task-T and Negotiation-T prompts is validated | both | B | pending |
| `FIT-a2a-t-sdk-negotiation-013` | Legacy Java negotiation API, server-side start and continue | Java | C | pending |

### FIT - authorization (6), task templates (7), notification (3), repository samples (4)

| Case | Verified | Stack | Batch | Status |
| --- | --- | --- | --- | --- |
| `FIT-a2a-t-sdk-authorization-001` | Policy-management messages for the four operations | both | A | passed on Python (process mode) |
| `FIT-a2a-t-sdk-authorization-002` | Low-risk change is approved automatically | both | A | passed on Python (process mode) |
| `FIT-a2a-t-sdk-authorization-003` | Medium-risk change waits for a manual approval | both | B | pending |
| `FIT-a2a-t-sdk-authorization-004` | High-risk change is denied and the requester stops | both | B | pending |
| `FIT-a2a-t-sdk-authorization-005` | Policy operation type outside the allowed four is rejected | both | B | pending |
| `FIT-a2a-t-sdk-authorization-006` | Authorization-T message from unstructured text | both | B | pending |
| `FIT-a2a-t-sdk-task-template-001` | Task-T prompt from data for every shipped Task-T template | both | A | passed on Python (process mode) |
| `FIT-a2a-t-sdk-task-template-002` | `generate_task_prompt` recognises the scenario | both | B | pending |
| `FIT-a2a-t-sdk-task-template-003` | Unmatched scenario is refused with `scenario.not_matched` | both | B | pending |
| `FIT-a2a-t-sdk-task-template-004` | Slot violations name the offending slot | both | B | pending |
| `FIT-a2a-t-sdk-task-template-005` | A custom template supplied through `local_file` is used | both | B | pending |
| `FIT-a2a-t-sdk-task-template-006` | Input longer than `A2AT_INPUT_TEXT_MAX_CHARS` is refused | both | B | pending |
| `FIT-a2a-t-sdk-task-template-007` | The same data renders the `en-US` and the `zh-CN` template | both | B | pending |
| `FIT-a2a-t-sdk-notification-001` | Incident subscription delivers Notification-T notifications | both | A | passed on Python (process mode) |
| `FIT-a2a-t-sdk-notification-002` | Service-recovery sequence delivers its notifications and completes | both | A | passed on Python (process mode) |
| `FIT-a2a-t-sdk-notification-003` | Subscription missing a required field is rejected | both | B | pending |
| `FIT-a2a-t-sdk-sample-001` | Python fault-management sample quick start | Python | A | passed (process mode) |
| `FIT-a2a-t-sdk-sample-002` | Python ran-energy-saving demo, three kinds on both channels | Python | A | passed (process mode) |
| `FIT-a2a-t-sdk-sample-003` | Java subscribe-incident and service-recovery samples | Java | C | pending |
| `FIT-a2a-t-sdk-sample-004` | Java negotiation and authorization demos against the stub | Java | C | pending |

### DFX (17)

| Case | Dimension | Verified | Stack | Batch | Status |
| --- | --- | --- | --- | --- | --- |
| `DFX-a2a-t-sdk-compatibility-001` | DFC | Envelopes of one SDK validate on the other, both directions | both | C | pending |
| `DFX-a2a-t-sdk-compatibility-002` | DFC | Python client negotiates with the Java agent | both | C | pending |
| `DFX-a2a-t-sdk-compatibility-003` | DFC | Java client negotiates with the Python agent | both | C | pending |
| `DFX-a2a-t-sdk-compatibility-004` | DFC | Behaviour is identical on JDK 21 and Python 3.13 | both | D | pending |
| `DFX-a2a-t-sdk-compatibility-005` | DFC | Template catalogues differ only by the known entries | both | C | pending |
| `DFX-a2a-t-sdk-security-001` | DFNS | LLM API key appears in no log or evidence file | both | D | pending |
| `DFX-a2a-t-sdk-security-002` | DFNS | TLS verification fails closed | both | D | pending |
| `DFX-a2a-t-sdk-security-003` | DFNS | Python sample webhook receiver answers 401 without a valid token | Python | D | pending |
| `DFX-a2a-t-sdk-reliability-001` | DFR | Transient LLM failure is retried | both | D | pending |
| `DFX-a2a-t-sdk-reliability-002` | DFR | Sustained failure stops after the configured attempts | both | D | pending |
| `DFX-a2a-t-sdk-reliability-003` | DFR | LLM timeout is honoured and does not block later calls | both | D | pending |
| `DFX-a2a-t-sdk-reliability-004` | DFR | Malformed LLM response is retried and then reported | both | D | pending |
| `DFX-a2a-t-sdk-diagnosability-001` | DFD | Rule-gate, template and slot failures report the same code on both SDKs | both | D | pending |
| `DFX-a2a-t-sdk-diagnosability-002` | DFD | Lifecycle events are logged on success and on failure | both | D | pending |
| `DFX-a2a-t-sdk-testability-001` | DFT | Configuration changes are visible from outside without a rebuild | both | D | pending |
| `DFX-a2a-t-sdk-testability-002` | DFT | Negotiation round count is exported through metrics and tracing | Python | D | pending |
| `DFX-a2a-t-sdk-performance-001` | DFP | `from_data` generation and validation stay within budget | both | D | pending |

### Coverage

50 cases in the table. Batch A delivers 12 test functions (the 10 FIT P0 rows and the two Python sample rows); 10 of them are parametrized over the two stacks (`python`, `java`) and 2 run on Python only. When every batch has landed the package holds 50 test functions: 13 `smoke` (all P0 rows), 36 `full`, 1 `slow`; 43 functions parametrized over the two stacks, 4 on Python only, 3 on Java only.

## Directory Structure

```text
e2e/a2a-t-sdk/
├── README.md                      # this file
├── conftest.py                    # markers, logging, the stack fixture (case directory, cleanup, failure scene)
├── test_negotiation.py            # FIT negotiation-001 … -013
├── test_authorization.py          # FIT authorization-001 … -006
├── test_task_template.py          # FIT task-template-001 … -007
├── test_notification.py           # FIT notification-001 … -003
├── test_sample.py                 # FIT sample-001 … -004
├── test_compat.py                 # DFX compatibility-001 … -005          (batch C)
├── test_security.py               # DFX security-001 … -003               (batch D)
├── test_reliability.py            # DFX reliability-001 … -004            (batch D)
├── test_diagnosability.py         # DFX diagnosability-001 … -002         (batch D)
├── test_testability.py            # DFX testability-001 … -002            (batch D)
├── test_performance.py            # DFX performance-001                   (batch D)
├── support/
│   ├── compose/                   # docker-compose.yml, Dockerfile.harness, Dockerfile.sample-python
│   ├── Makefile                   # images, up, ps, logs, down, case-list, case-clean
│   ├── a2at/                      # Python package `a2at`: the harness
│   │   ├── bootstrap.py           #   prerequisite builder: SDK checkouts, the Python environment, the Java build (cache e2e/.a2at-cache)
│   │   ├── stack.py               #   stack controller: starts the stub LLM and the agent, runs the harness commands, cleans up
│   │   ├── agent/                 #   reference agent (a2a-sdk REST server + SDK facades + scenario engine)
│   │   ├── ref_client.py          #   a2at-ref-client: stream / generate / validate / check / tamper / fetch
│   │   ├── ref_check.py           #   a2at-ref-check: --golden, --json-equal, --headings-against, --interop, --catalog-diff, --secret, --same-image
│   │   ├── stubllm.py             #   OpenAI-compatible stub LLM with /__control and /__log
│   │   ├── sdkfacade.py           #   thin wrapper over A2ATClient / A2ATServer + evidence log
│   │   ├── inspect.py             #   readers over events.jsonl / agent.jsonl for the assertions
│   │   ├── samples.py             #   the repository samples of the Python SDK (sample-001, sample-002)
│   │   ├── config.py, paths.py, env.py, fsutil.py, evidence.py, testing.py, wait.py, case_clean.py, sample_env.py
│   ├── requirements/              # python-stack.in and python-stack.lock: the Python stack's third-party packages, hash-pinned
│   └── tools/                     # make_golden.py (golden prompts, matrix, validate set, expected.json),
│                                 # make_stub.py (stub LLM scripts), static_check.py (collection + marker audit + helper checks)
└── static/
    ├── golden/negotiation/        # 28 golden Negotiation-T envelopes: 14 matrix entries x en-US / zh-CN
    ├── negotiation-matrix.json    # the 14 entries of negotiation-009 (every entry carries a wrong performative on purpose)
    ├── negotiation/               # content fixtures, schemas.json, validate-set/ (8 entries + expected.json), the two crafted accept envelopes
    ├── task/ authz/ notification/ # family fixtures, each directory with its expected.json for peer validation
    ├── text/ prompts/ legacy/     # unstructured inputs, pre-rendered prompts, legacy Java negotiation fixtures
    ├── scenario/                  # JSON scenario scripts that drive the reference agent
    ├── stub/python/               # stub LLM scripts of the Python stack (default.json is the happy-path script)
    └── custom-templates/          # the local_file template of task-template-005       (batch B)
```

The Python helpers live in `support/a2at/` (import name `a2at`) rather than in a `utils/` directory: the openan-installation package already owns the module name `utils`, and the distinct name keeps the two packages importable in one pytest session.

## How the Harness Works

The SDKs are in-process libraries without transport, so every case drives the SDK through a **reference agent** and a **reference client** that only forward between the A2A REST binding and the SDK facades.

| Piece | What it does |
| --- | --- |
| Reference agent (`a2at-agent-python`, `a2at-agent-java`) | Serves an AgentCard at `/.well-known/agent-card.json` and `message:send` / `message:stream`. All behaviour comes from a JSON scenario script (`A2AT_SCENARIO`): which negotiation type to propose, when to accept / reject / abort, the authorization decision table, the notification schedule. Every facade call is appended to `agent.jsonl` of the case directory with method, facade, template URI, result or error (class, code, error entries); the log starts empty at every agent start. Control endpoints: `/validate`, `/check`, `/__config`, `/__approval`, `/__scenario`, `/__evidence`, `/__state`, `/healthz`. `A2ATServer` generates Negotiation-T prompts only; the agent answers the Notification-T and Authorization-T generations through `A2ATClient`, which is the only facade that has them. |
| Harness CLI (`a2at-ref-client`) | Runs as a local process of the bootstrapped environment (inside `a2at-harness` on the Compose network in compose mode). `stream` runs one negotiation / authorization / notification conversation and writes `events.jsonl` with the client's requests and the agent's events in order; `generate` renders prompts and envelopes from fixture data, from text, from a matrix or lists the catalogue; `validate`, `check` and `fetch` call the agent's control endpoints; `tamper` alters one line of a generated prompt. Every facade call is appended to `client.jsonl`. |
| Checkers (`a2at-ref-check`) | `--golden` (prompt text, key order, template and performative against the golden files), `--json-equal` (peer-validation answers against `expected.json`), `--headings-against` (headings of a rendered prompt against its template), and for later batches `--interop`, `--catalog-diff`, `--secret`, `--same-image`. Exit 0 when every check passes. |
| Stub LLM (`mock-llm`) | OpenAI-compatible `chat.completions` endpoint. The SDK sends the JSON schema of every structured call as a system message, so the stub identifies the call by the property signature of that schema (slot extraction, scenario recognition, the negotiation content extractions, the two semantic validations) and selects a rule from `static/stub/<sdk>/default.json` by call type, negotiation phase and type, extension and template. The two semantic validations are answered from the message under validation itself - the parameter value lines the template sections declare - so peer validation returns whatever the generator supplied. Slot extraction from data reads the `[input]` section; extraction from text uses the scripted answers of the text fixtures. `/__control` selects a script and injects faults (`none`, `fail-then-succeed`, `down`, `slow`, `malformed`, `echo-auth`); `/__log` returns the request log with status codes. |
| Samples (`sample-py-*` in compose mode) | The `a2a-t-sample` sources of the pinned SDK revision with their own `.env`; they run with their built-in mock LLM (blank `A2AT_LLM_API_KEY`), as their README says, and never touch the stub. |
| Prerequisite builder (`a2at.bootstrap`) | Clones the two SDK repositories at the pinned revisions, creates the Python stack's virtual environment from the hash-pinned lock file with the SDK installed from its checkout, and builds the Java SDK with Maven - all under `e2e/.a2at-cache`, once per revision. |
| Stack controller (`a2at.stack.Stack`) | The test runner's side: starts the stub LLM and the agent of the stack under test with the scenario of the case, runs the harness commands, reads the case directory, captures the scene of a failed case and cleans up. The same object serves both run modes. |

Assertions read three sources: the conversation captured by the client (`events.jsonl`), the evidence logs (`agent.jsonl`, `client.jsonl`) and the files the CLI writes. Negotiation-T prompt texts are compared byte for byte with `static/golden/negotiation/`, which is shared by both stacks; Task-T, Notification-T and Authorization-T prompts are compared structurally (headings in order, slot values present) because the two SDKs render the `(required)` / `(optional)` markers differently.

The golden files, the negotiation matrix, the validate set and the `expected.json` documents are generated with the real SDK by `python support/tools/make_golden.py e2e/a2a-t-sdk/static` and the stub scripts by `python support/tools/make_stub.py e2e/a2a-t-sdk/static`; review the diff of `static/` after every run of either.

## Suite Lifecycle

`A2AT_STACK_MODE` selects where the pieces run:

- **`process`** (default): the stub LLM, the reference agents, the harness CLI and the samples run as local processes of a virtual environment the suite builds itself (`support/a2at/bootstrap.py`): the two SDK repositories are cloned at their pinned revisions, the Python stack's environment is created from the hash-pinned `support/requirements/python-stack.lock` with `a2a-t-sdk` installed from its checkout, and the Java SDK is built with Maven into a private repository. Everything lands in `e2e/.a2at-cache` (`A2AT_CACHE_DIR`), keyed by revision and lock-file content, so the work happens once; a cache hit costs about a second, a cold build on a Windows development machine about five minutes (clone, 44 packages, SDK build). The host needs Python 3.12+ and git; the Java rows additionally JDK 17+ and Maven and skip with the reason when they are missing.
- **`compose`**: the same pieces are services of the Compose project `a2at-sdk`, built from the pinned SDK revisions; the host needs Docker and Compose v2. Kept as an optional mode; not executed yet.

Session (`install_env`): load `e2e/.env`; in process mode build or reuse the prerequisites and point every harness process at the environment's interpreter; in compose mode build the images, start `mock-llm` and stop the project at the end.

Per case (`stack`): a fresh case directory under `EVIDENCE_DIR/a2a-t-sdk/<case-id>-<stack>`; the fixture is parametrized over `python` and `java` (`stack_name`) and the case starts the stack with its scenario (`stack.start(scenario)`, `stack.restart(scenario)` for a second scenario). When a case fails, the fixture saves the scene under `EVIDENCE_DIR/a2a-t-sdk/scenes/<case-id>-<stack>/` (the case directory without the SDK env files, the stub request log, and in compose mode `docker compose ps -a` and the service logs) before stopping the services. Every case ends with `assert stack.clean() == []`: `clean()` stops the agent and the sample services, resets the stub overrides, deletes the case directory and returns what is left (directory, listening ports or containers, stub overrides); the fixture runs the same cleanup for a case that did not reach its last assertion, and a leftover is reported as `HOST LEFT DIRTY` in `test-run.log`. `make -C e2e/a2a-t-sdk/support case-clean CASE=<case-id>-<stack>` runs the same steps by hand.

## Prerequisites

1. Python 3.12+ with pytest for the test runner, and git. Nothing else is installed by hand: the suite builds its own environment.
2. Network access to GitHub and PyPI on the first run (the SDK repositories are cloned and the locked packages downloaded), or a restored `e2e/.a2at-cache`.
3. For the Java rows (from batch C on): JDK 17+ and Maven 3+ on `PATH` (`A2AT_JAVA_HOME` names the JDK otherwise); without them the `java` items skip with the reason.
4. The three ports the Python samples fix (5001, 8000, 9000) free on the loopback for `sample-001` / `sample-002`.
5. `A2AT_SDK_PYTHON_REF` and `A2AT_SDK_JAVA_REF` point at revisions that contain the templates and facade APIs listed in the plan's Appendix A (defaults: `f768f5d` and `6f28698`).

Docker is needed only for the optional compose mode.

## Environment Variables

Loaded from `e2e/.env` (template: `e2e/.env.template`); no real credential is needed because the LLM is a stub.

| Variable | Used by | Default / behaviour |
| --- | --- | --- |
| `A2AT_STACK_MODE` | runner | `process`; `compose` runs the pieces as Docker Compose services |
| `A2AT_CACHE_DIR` | bootstrap | `e2e/.a2at-cache`: SDK checkouts, the Python environment, the pip cache, the Maven repository; restore it in CI to skip the first-run build |
| `A2AT_BASE_PYTHON` | bootstrap | the interpreter running pytest; must be Python 3.12+, it creates the Python stack's environment |
| `A2AT_SDK_PYTHON_REF`, `A2AT_SDK_JAVA_REF` | bootstrap, compose | `f768f5d` and `6f28698` (`main` of the two repositories); branch, tag or commit |
| `A2AT_SDK_PYTHON_URL`, `A2AT_SDK_JAVA_URL` | bootstrap | the `project-openan` repositories on GitHub |
| `A2AT_SDK_PYTHON_SRC`, `A2AT_SDK_JAVA_SRC` | bootstrap | empty: the repositories are cloned; otherwise existing checkouts are used as they are |
| `A2AT_JAVA_HOME` | Java stack | names the JDK for the Maven runs when it is not the one on `PATH` |
| `A2AT_MOCK_LLM_PORT`, `A2AT_AGENT_PORT_BASE` | all | `18099` and `18080` (the Python agent; the Java agent takes the next port); process mode picks free ports when the variables are not set |
| `A2AT_SAMPLE_REGISTRY_PORT`, `A2AT_SAMPLE_PORT`, `A2AT_SAMPLE_WEBHOOK_PORT` | samples | `5001`, `8000`, `9000` (the ran-energy-saving demo fixes these three) |
| `A2AT_LLM_API_KEY` | all | empty: the runner fills the fixed placeholder `sk-a2at-stub-placeholder`; both SDKs refuse to construct a facade with a blank key |
| `A2AT_COMMAND_TIMEOUT`, `A2AT_SAMPLE_TIMEOUT` | runner | `600` s per harness command, `900` s per sample run |
| `EVIDENCE_DIR` | all | `evidence/` relative to the working directory (existing contract) |

## Labels

pytest markers on every case, mirroring the openan-installation package:

- feature: `a2a-t-sdk`
- milestone: `26-winter`
- case id: `FIT-a2a-t-sdk-negotiation-001` etc.
- priority: `P0` / `P1` / `P2`
- execution: `smoke` / `full` / `slow`
- stack: `python` / `java` (added by the parametrization; the sample and legacy rows carry one)

`--strict-markers` stays on; every marker, including the 50 case ids, is registered in `conftest.py`. `support/tools/static_check.py` audits the markers of every collected item against the case table.

## How to Run

From the repository root, one feature directory per invocation:

```bash
cp e2e/.env.template e2e/.env          # once; no real values are required for this package
cd e2e
pytest a2a-t-sdk/ -m "not slow"        # everything except performance-001
pytest a2a-t-sdk/ -m smoke              # the P0 rows
pytest a2a-t-sdk/test_negotiation.py -k "python and not legacy"   # one topic on one stack
pytest a2a-t-sdk/ -m "FIT-a2a-t-sdk-negotiation-007"             # one case
```

The first run builds the prerequisites into `e2e/.a2at-cache` (about five minutes on a Windows development machine; the pip and Maven caches make a rebuild after a revision change faster) and every later run reuses them. `performance-001` is `slow` and takes about 20 minutes. The prerequisites can also be built ahead of a run: `cd e2e && python -m a2at.bootstrap python` (and `java` on a host with the toolchain), with `PYTHONPATH=e2e/a2a-t-sdk/support`.

The optional compose mode needs Docker and Compose v2 and builds the images on first use:

```bash
A2AT_STACK_MODE=compose pytest a2a-t-sdk/       # Windows PowerShell: $env:A2AT_STACK_MODE = "compose"
```

Static checks that run anywhere (collection of the whole package, marker audit against the case table, unit checks of the pure helpers and of the prerequisite builder and its lock file):

```bash
cd e2e && python a2a-t-sdk/support/tools/static_check.py
```

### In CI

A CI job needs Python 3.13 (and, once the Java rows run, JDK 17 and Maven), network or a restored cache, and nothing else; no Docker, so Kubernetes-style runners work. Cache `e2e/.a2at-cache` keyed by the two SDK revisions and the lock file, and upload `e2e/evidence/a2a-t-sdk` when the job fails. As a GitHub Actions job:

```yaml
- uses: actions/setup-python@v5
  with: { python-version: "3.13" }        # the validated version; 3.12, the SDK's minimum, is exercised by compatibility-004
- uses: actions/setup-java@v5
  with: { distribution: temurin, java-version: "17" }        # Java rows, from batch C on
- uses: actions/cache@v4
  with:
    path: e2e/.a2at-cache
    key: a2at-${{ runner.os }}-py3.13-${{ hashFiles('e2e/a2a-t-sdk/support/requirements/python-stack.lock') }}
- run: pip install pytest && cd e2e && pytest a2a-t-sdk/ -m "not slow"
- uses: actions/upload-artifact@v4
  if: failure()
  with: { name: a2a-t-sdk-evidence, path: e2e/evidence/a2a-t-sdk }
```

The bootstrap keys every cached directory by the SDK revision, so the cache key does not have to change when a revision moves: the old directory is simply no longer used (add the two revisions to the key to keep the cache small).

## Implementation Batches

The batches below are the order in which the code lands; each batch ends with the static checks and with a real run before the next one starts.

| Batch | Content | Cases | State |
| --- | --- | --- | --- |
| A | Prerequisite builder, stub LLM, Python reference agent, harness CLI and checkers, `conftest.py`, fixtures and tests of the P0 rows and of the Python samples, markers, `.env.template`, optional Compose files, tools for the golden files, the stub scripts and the static checks | the 10 FIT P0 rows on Python (the same functions then run on Java in batch C), `sample-001`, `sample-002` | code complete; 12/12 passed on the Python stack in process mode from the bootstrapped environment (2026-12-01, a2a-t-sdk 1.2.1, a2a-sdk 1.1.2, Python 3.13, Windows); the Java stack is verified in batch C, the optional compose mode when it is first run |
| B | Remaining negotiation, authorization, task-template and notification fixtures and flows on Python | FIT `full` rows (24) | pending |
| C | Java reference agent (Maven module on `a2a-java`), Java sample services, stack parametrization for every "both" row, cross-language and catalogue checks | `negotiation-013`, `sample-003`, `sample-004`, `compatibility-001/002/003/005` | pending (the `java` items of batch A skip until `support/java/pom.xml` lands) |
| D | Fault injection, log and OTel checks, runtime matrix, benchmark | `security-*`, `reliability-*`, `diagnosability-*`, `testability-*`, `compatibility-004`, `performance-001` | pending |

## Known Limitations

1. Batch A has run on the Python stack in process mode only. The Java part of the prerequisite builder (clone, Maven build of the SDK and of the agent jar) is written to the same contracts but has not been executed - the development machine has no JDK - and runs first in batch C. The optional Compose files have not been executed either; a value that a first run disproves is corrected in the case table together with the code (plan §5.4).
2. The stub LLM scripts follow the prompt formats of the pinned revisions; the request log names the call type, phase, type, extension and template of every call, so an SDK prompt change fails the case with a `no rule matches ...` stub error instead of passing silently. The two semantic validations are language-independent (they read the template sections); slot extraction from text and scenario recognition are scripted for the `en-US` text fixtures.
3. The golden Negotiation-T envelopes are generated with the Python SDK, reviewed and frozen; the Java SDK must reproduce them byte for byte (`negotiation-009` and `compatibility-001`).
4. `testability-002` runs on Python only: Java `main` has no metrics or tracing facility.
5. `negotiation-013` covers the server side of the legacy Java API only; client-side `receiveNegotiation` registers no negotiation type at the pinned revision (to be filed as a defect).
6. The Python samples fix their ports (`run_demo.py` hardcodes 5001 and 8000, the webhook receiver 9000). In compose mode they stay inside the Compose network; in process mode the three ports must be free on the loopback.
7. The Python stack's environment is built by the interpreter that runs pytest, so the stack runs on that interpreter's minor version. The lock file was generated and the suite was run on Python 3.13; 3.12, the SDK's minimum, is first exercised by `compatibility-004` (batch D), so a CI job should pin 3.13 until then.
