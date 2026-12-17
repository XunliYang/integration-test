# E2E Test Suite Execution Guide

This guide explains how to install test dependencies, prepare suite-specific environments, and run the tests under `e2e/`. It covers full-suite execution, a single directory, a single Python file, and a single test case.

## 1. Prepare the test process

### 1.1 Create and activate a virtual environment

The following example uses Linux/macOS and Python 3.12. Use a clean environment for the suite you intend to run rather than installing every suite's dependencies by default:

```bash
cd ~/openan/integration-test/e2e
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
```

If the repository is located elsewhere, update the path in the first command. After opening a new terminal, activate `.venv` again. Run subsequent Python commands from `e2e/` with the intended environment activated.

### 1.2 Install the target suite's dependencies

Install the requirements for the target suite:

```bash
python -m pip install -r <test-directory>/requirements.txt
```

Each `requirements.txt` contains the direct test-process dependencies needed for whole-directory collection and the default test path. Even `--collect-only` imports `conftest.py` and test modules, so these packages must be installed before collection.

These files deliberately do **not** install:

- External services such as Center, Registry, databases, Milvus, Neo4j, or model endpoints.
- System tools such as kubectl, Helm, Docker, Git, curl, JDK, Maven, or Node.js.
- Product-process environments used through `OC_DRIVER_PYTHON`, `REGISTRY_DRIVER_PYTHON`, or `OPENAN_DEMO_PYTHON`.
- Source-only SDK revisions or optional profile dependencies.

Do not create or install a single all-suite requirements file: it would mix unrelated profiles and product environments without resolving the suite-isolation requirements.

### 1.3 Install source-only SDK revisions separately

The A2A-T requirements install the published `1.2.1` baseline. To test an unpublished A2A-T revision instead, install the intended checkout after the base requirements:

```bash
export A2AT_SDK_SRC=/absolute/path/to/a2a-t-sdk-python
python -m pip install -e "$A2AT_SDK_SRC"
```

The 26-winter baseline is `workflow-exec-engine==1.0.0`, published on PyPI (source tag `v1.0.0`, revision `b418ca81`). Install it for `orchestration-center` and `workflow-engine-sdk-python`:

```bash
python -m pip install "workflow-exec-engine==1.0.0"
```

To test a different source revision instead, install the checkout with:

```bash
export WORKFLOW_SDK_SRC=/absolute/path/to/workflow-engine-sdk-python
python -m pip install -e "$WORKFLOW_SDK_SRC"
```

The `-e` option installs a Python package; it is not a pytest option and does not require an additional `PYTHONPATH`. `E2E_PY_SDK_REPO_PATH` is a separate, case-specific setting used by `test_sdk_host_declaration.py` to import `examples.psop_reporting_demo` from the SDK repository root.

### 1.4 Configure environment variables

For suites that load it, create `e2e/.env` and fill in the required environment-specific values:

```bash
cp .env.template .env
```

On Windows PowerShell, use:

```powershell
Copy-Item .env.template .env
```

`.env` contains environment-specific settings and must not be committed to Git. Some suites do **not** load this file automatically; see [Environment loading rules](#3-environment-loading-rules) and export those variables directly in the shell or CI job.

## 2. Suite setup and execution matrix

Run the Python commands below from `e2e/` unless the suite row says otherwise. Each row is an independent test process. The linked suite README remains the authoritative source for detailed profiles and deployment contracts.

| Suite | Install and prepare | Required services and configuration | Execute |
| --- | --- | --- | --- |
| [a2a-t-sdk](a2a-t-sdk/README.md) | `python -m pip install -r a2a-t-sdk/requirements.txt` | No live LLM or A2A server. Keep the committed JSON resources. Create `e2e/.env` with `A2AT_LLM_*` values accepted by the SDK constructor; dummy values are sufficient because the LLM is mocked. | `python -m pytest a2a-t-sdk/` |
| [knowledge-service](knowledge-service/README.md) | `python -m pip install -r knowledge-service/requirements.txt` | A running Knowledge Service with registered models. Set `KS_BASE_URL` or `KS_API_URL`; local auth also needs `KS_ADMIN_USERNAME/PASSWORD`. `run_fit.sh` and `run_sit.sh` load `e2e/.env` and generate missing fixtures; `run_smoke.sh` requires exported variables and does not generate fixtures. PostgreSQL, OpenSearch, and model endpoints belong to the deployed product, not the test venv. | `knowledge-service/run_fit.sh`; smoke: `knowledge-service/run_smoke.sh`; SIT has a separate destructive Compose runner documented in the suite README. |
| [observability-center frontend](observability-center/README.md) | Install Node.js with ESM support; no pip or npm test dependency is required. Provide the product `src` checkout. | No live query-service, Prometheus, Grafana, or browser. Export `OBS_CENTER_SRC=/absolute/path/to/observability-center/src`. The runner executes files serially and may create minimal React stubs. | `node observability-center/frontend/run-all.mjs`; a single `.test.mjs` file may also be run directly. |
| [observability-center query-service](observability-center/README.md) | `python -m pip install -r observability-center/query-service/requirements.txt` | Start the query-service and **export** `OBS_QUERY_SERVICE_URL`. Detail/trace/log/metric cases also need at least one ingested workflow; trace requires non-empty `resourceSpans`. | `python -m pytest observability-center/query-service/` |
| [observability-sdk-java](observability-sdk-java/README.md) | Install JDK 17 and Maven. Install the selected SDK and log4j2 artifacts into the local Maven repository as documented by the suite. | No Collector or storage stack is required; tests use in-memory exporters. Keep the documented unreachable endpoint available for the negative export case. | `mvn -f observability-sdk-java/pom.xml test` |
| [openan-demo](openan-demo/README.md) | `python -m pip install -r openan-demo/requirements.txt`. Task-T cases also need the selected Workflow SDK/A2A-T environment; mockagent child processes use a compatible product interpreter. | Cases 001/002 need a disposable mockagent management deployment, Registry, and the complete `E2E_DEMO_*` contract. Cases 003/004/heartbeat start local copies and need the `openan-demo` source. Set `OPENAN_DEMO_REPO` or `OPENAN_DEMO_PYTHON` for non-default layouts. | `python -m pytest openan-demo/`; never share a pytest process with `workflow-engine-sdk-python`. |
| [openan-installation](openan-installation/README.md) | `python -m pip install -r openan-installation/requirements.txt`; install profile-specific host tools. | Set `OPENAN_INSTALL_MACHINE_PROFILE`; most profiles also need `OPENAN_INSTALL_REPO_PATH`. Prepare a dedicated Linux VM, existing K8s cluster, Docker/Compose host, offline bundles, LLM, and other `OPENAN_INSTALL_*` inputs required by the selected cases. | `python -m pytest openan-installation/`; strictly serial, no xdist, and only on disposable hosts/clusters. |
| [openan-portal](openan-portal/README.md) | `python -m pip install -r openan-portal/requirements.txt`, then `python -m playwright install chromium` | All browser cases need a served `OPENAN_PORTAL_URL`. Configure Center authentication when enabled. Registry and live-replay cases additionally need the corresponding URLs, tokens, disposable services, and Workflow SDK environment described by the suite. | `python -m pytest openan-portal/` |
| [orchestration-center](orchestration-center/README.md) | `python -m pip install -r orchestration-center/requirements.txt`, then install the selected Workflow SDK source. `curl` must be available for the legacy HTTP helper. | Deploy OC + Registry, or provide `OC_REPO_PATH` for test-owned local Center processes. Set `ORCHESTRATION_CENTER_URL/ORCH_ACCESS_PASSWORD` and Registry values for deployed cases. Driver, role, dispatch, SQL, and model-stub cases have additional suite-specific inputs. | `python -m pytest orchestration-center/`; strictly serial and no xdist. |
| [registry-center](registry-center/README.md) | `python -m pip install -r registry-center/requirements.txt`; Git is needed for source snapshots. | For a deployed Registry, set `REGISTRY_CENTER_URL` and an administrative `REGISTRY_ACCESS_TOKEN`. For test-owned Registry processes, set `E2E_REGISTRY_REPO_PATH` and provide a compatible product interpreter. Browser, storage, vector, graph, semantic, and heartbeat profiles have separate requirements. | `python -m pytest registry-center/`; run incompatible profiles in separate invocations. |
| [system-integration](system-integration/README.md) | `python -m pip install -r system-integration/requirements.txt` | Pre-start Registry, OC, sample Host/SPN agents, and—where required—mockagent and Mock LLM. Set `ORCHESTRATION_CENTER_URL`, `REGISTRY_CENTER_URL`, `ORCH_ACCESS_PASSWORD`, `MOCK_LLM_URL`, and scenario-specific values. The Linux `start_sit_stack.sh` helper can prepare the stack. | `python -m pytest system-integration/`; strictly serial, no xdist, and never combined with `openan-installation`. |
| [workflow-engine-sdk-python](workflow-engine-sdk-python/README.md) | `python -m pip install -r workflow-engine-sdk-python/requirements.txt`, then install the selected Workflow SDK source and its A2A-T dependencies. | Local DAG cases use only SDK stubs. Reporting/dispatch cases may need OC, Registry, mockagent, loopback peers, or PostgreSQL. Configure `OC_REPO_PATH`, `E2E_PY_SDK_REPO_PATH`, `MOCKAGENT_SEED_CARDS`, and deployment values only for the cases that require them. | `python -m pytest -c workflow-engine-sdk-python/pytest.ini workflow-engine-sdk-python/ -m "smoke or full"` |
| [workflow-engine-sdk-java](workflow-engine-sdk-java/README.md) | Install JDK 17+ and Maven; install the selected Java SDK and samples into the local Maven repository. | Java FIT requires OC; case 001 also needs Registry and a published agent. Export `ORCHESTRATION_CENTER_URL`, `E2E_JAVA_OC_TOKEN`, and case-specific values directly to Maven. DFX profiles optionally need `E2E_DFX_PYTHON` or `E2E_DFX_WORKBENCH=1`. | `mvn -f workflow-engine-sdk-java/pom.xml test` |

## 3. Environment loading rules

Do not assume that copying `.env.template` is sufficient for every suite.

| Loading behavior | Suites and variables |
| --- | --- |
| `e2e/.env` is loaded by suite code or its run script | A2A-T client/server construction; knowledge-service `run_fit.sh` and `run_sit.sh` (but not `run_smoke.sh`); openan-installation through `load_env()`; system-integration; suites using `framework.live`, including the deployment helpers in Portal, Registry, Orchestration Center, and Workflow SDK Python. Process-environment values take precedence where `framework.live.setting()` is used. |
| Shell/CI export is required | `KS_*` when using `run_smoke.sh` or invoking knowledge-service tests directly; `OBS_CENTER_SRC` for the observability frontend; `OBS_QUERY_SERVICE_URL` for query-service; all Workflow SDK Java variables; `OPENAN_DEMO_REPO` and `OPENAN_DEMO_PYTHON`; other variables read directly with `os.environ` or `System.getenv`. |
| Product interpreters have their own environments | Dependencies and configuration for `OC_DRIVER_PYTHON`, `REGISTRY_DRIVER_PYTHON`, and `OPENAN_DEMO_PYTHON` come from the corresponding product checkout and interpreter, not the test suite's `requirements.txt`. |

For a shell-only variable, use an explicit export before the test command:

```bash
export OBS_QUERY_SERVICE_URL=http://127.0.0.1:8000
export OBS_CENTER_SRC=/absolute/path/to/observability-center/src
```

## 4. Optional profile dependencies

Install optional dependencies only when running the corresponding cases. Product services and profile settings remain necessary after installing these packages.

| Profile | Additional test-process installation | Additional configuration |
| --- | --- | --- |
| Registry browser cases | `python -m pip install playwright` followed by `python -m playwright install chromium` | `REGISTRY_WEB_URL` and case-specific gateway/login/heartbeat settings |
| SQL storage cases in OC, Registry, or Workflow SDK | `python -m pip install psycopg2-binary pymysql` | The relevant `E2E_SQL_POSTGRESQL_*` or `E2E_SQL_MYSQL_*` connection contract and disposable databases |
| Registry vector and graph cases | `python -m pip install pymilvus neo4j` | `E2E_REGISTRY_MILVUS_*`, `E2E_REGISTRY_GRAPH_PROFILE`, and `E2E_REGISTRY_NEO4J_*` as applicable |
| OC PDF cases | `python -m pip install PyMuPDF` | The PDF fixture and Center configuration required by the case |
| Demo Task-T and Portal live replay | Install the selected Workflow SDK and A2A/A2A-T dependencies; provide a compatible product interpreter where required | The deployment, Registry, Center, and disposable fixture contract documented by the suite |
| System-integration real LLM | No additional test-runner package beyond `system-integration/requirements.txt` | Configure the product components with a real model and run with `SIT_LLM_MODE=real` |
| Workflow SDK Java DFX | Prepare the Python Workflow SDK environment for `E2E_DFX_PYTHON` when required | `E2E_DFX_PYTHON` or the dedicated Workbench profile; export variables directly to Maven |

## 5. Validate the setup before a live run

After installing a suite's requirements, validate dependency consistency and collection separately:

```bash
python -m pip check
python -m pytest <test-directory>/ --collect-only -q
```

Use the suite-specific configuration where provided:

```bash
python -m pytest -c knowledge-service/pytest.ini knowledge-service/tests/ --collect-only -q
python -m pytest -c workflow-engine-sdk-python/pytest.ini workflow-engine-sdk-python/ -m "smoke or full" --collect-only -q
```

Collection validates imports, not service readiness or case success. Some `conftest.py` files create evidence directories or probe configured endpoints, so run collection in an isolated test environment. A run that skips every case is not a successful integration test; compare collected, executed, passed, failed, and skipped counts with the intended scope.

## 6. Run the full test suite (run each suite independently)

**Do not use `python -m pytest ./` to run the full test suite.** `./` is an explicit path that recursively collects the entire `e2e/` directory, bypassing `testpaths` and loading conflicting suites into one Python process.

The root `pytest.ini` includes the following suites in `testpaths`. Prepare each suite independently before running its command:

```bash
python -m pytest openan-installation/
python -m pytest orchestration-center/
python -m pytest registry-center/
python -m pytest -c workflow-engine-sdk-python/pytest.ini workflow-engine-sdk-python/ -m "smoke or full"
python -m pytest openan-portal/
python -m pytest openan-demo/
python -m pytest a2a-t-sdk/
```

The following suites are outside the root `testpaths` and also require independent invocations:

```bash
python -m pytest -c knowledge-service/pytest.ini knowledge-service/tests/
python -m pytest observability-center/query-service/
python -m pytest system-integration/
```

Running `python -m pytest` without arguments uses only the root `testpaths`, but it is still not a reliable one-command full-suite entry point because module-name conflicts remain between suites. Node and Java suites use the separate commands in the execution matrix.

## 7. Run a single directory, file, or case

### Single directory

```bash
python -m pytest orchestration-center/
```

General format:

```text
python -m pytest <test-directory>/
```

### Single Python file

```bash
python -m pytest orchestration-center/test_workflow_query.py
```

General format:

```text
python -m pytest <test-directory>/<test-file>.py
```

### Single test case

Use a pytest node ID by appending `::<test-function-name>` to the file path:

```bash
python -m pytest orchestration-center/test_workflow_query.py::test_workflow_query_001_stable_pagination_with_has_more
```

General format:

```text
python -m pytest <test-directory>/<test-file>.py::<test-function-name>
```

If you do not know the complete node ID, collect cases without running them:

```bash
python -m pytest orchestration-center/test_workflow_query.py --collect-only -q
```

For parameterized cases, use the complete node ID printed by pytest, including the parameter identifier, such as `::test_example[param-01]`.

Marker conventions differ between suites. Some suites expose bare `P0`, `smoke`, or Case ID markers, while others store those values as marker arguments that cannot be selected with `-m P0` or `-m smoke`. Check the suite README and use a node ID when value-based marker selection is unsupported.

## 8. Common collection errors

| Error or warning | Cause and resolution |
| --- | --- |
| `ModuleNotFoundError: No module named 'httpx'` or `bcrypt` | The current interpreter is missing target-suite dependencies. Activate the correct venv, install that suite's `requirements.txt` with `python -m pip`, and use the same interpreter for pytest. |
| `ModuleNotFoundError: No module named 'a2a_t'` or `workflow_engine` | The required SDK is missing. Install the published A2A-T baseline or the intended source revision; install the Workflow Engine source revision specified by the test plan. |
| `another feature package's 'utils' is already imported` | `openan-installation` and `system-integration` use the same top-level `utils` package name and must run in separate pytest processes. |
| `ModuleNotFoundError: No module named '_support.callbacks'` | The top-level `_support` packages in `workflow-engine-sdk-python` and `openan-demo` conflict. Run the suites separately and use the Workflow SDK's own `pytest.ini`. |
| Collection succeeds but all cases skip | Check required URLs, tokens, profiles, fixtures, and service readiness. A zero-execution run does not demonstrate integration coverage. |
| `PytestDeprecationWarning` (`asyncio_default_fixture_loop_scope`) | This is a pytest-asyncio compatibility warning, not the reason collection was interrupted. Check subsequent `ERROR collecting` and `ModuleNotFoundError` messages. |

## Notes

- Refer to each suite's `README.md` for detailed profiles, optional variables, cleanup behavior, and execution restrictions.
- `openan-installation` and `system-integration`, as well as `workflow-engine-sdk-python` and `openan-demo`, must run in separate pytest processes.
- Node and Java suites do not use Python `requirements.txt`; use the Node/Maven setup documented in the execution matrix and their own suite runbooks.
