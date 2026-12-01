# registry-center integration suite

Runs the 40 planned FIT cases of
`docs/plans/26-winter/testcases-registry-center.csv` against a registry-center
process started on the test host. No cluster and no container runtime are
needed: the fixtures start the service and its dependencies (PostgreSQL, MySQL,
Neo4j, the management app) as ordinary processes.

## Prepare the host

```
python3 e2e/registry-center/prepare.py --check   # report what is missing
sudo python3 e2e/registry-center/prepare.py      # download, unpack and configure it
```

The script is idempotent: a step that is already satisfied is skipped, and
each step verifies that its result works (the binary runs, the browser
launches) rather than that a file exists. It fetches the registry-center
source at the commit under test, creates a virtual environment from the
service's own `requirements.txt` plus the test tooling, and installs
PostgreSQL 14, MySQL 8, Neo4j, a Java 21 runtime, the APOC plugin, the
management app bundle and Playwright's Chromium under the paths below.

| What | Default | Override with |
|------|---------|---------------|
| root of the runtime (`src/`, `neo4j/`, `jre/`, `pw-browsers/`, `downloads/`) | `~/.cache/rc-e2e` | `RC_E2E_HOME` |
| registry-center source | `$RC_E2E_HOME/src` | `RC_SRC` |
| virtual environment | `e2e/.venv` (this repository) | `RC_VENV` |
| Python that runs the service | the interpreter that runs pytest | `RC_PYTHON` |
| PostgreSQL 14 build | `/opt/rc-pg` | `RC_PG_HOME` |
| MySQL 8 build | `/opt/rc-mysql` | `RC_MYSQL_HOME` |
| Neo4j | `$RC_E2E_HOME/neo4j/neo4j-community-5.26.14` | `RC_NEO4J_HOME` |
| Java runtime | `$RC_E2E_HOME/jre/jdk-21.0.13.1+2-jre` | `RC_JAVA_HOME` |
| Production bundle of `registry-center-web` | `$RC_SRC/registry-center-web/dist` | `RC_WEB_DIST` |
| Playwright Chromium | `$RC_E2E_HOME/pw-browsers` | `PLAYWRIGHT_BROWSERS_PATH` |

The virtual environment is the repository's own `e2e/.venv`, ignored by git
like the one the openan-installation suite uses, so the commands are the same
`./.venv/bin/python` from `e2e/`. The PostgreSQL, MySQL and Neo4j servers are
started as `nobody`, so their files must be reachable by that user: the two
databases therefore default to `/opt`, and Neo4j must not be pointed under a
home directory. `prepare.py` must run as root for the same reason. Building
the management app bundle needs `node` and `npm` on `PATH`.

`prepare.py` creates `e2e/.venv` with the Python it is started with.

The script does not install system packages. On a minimal host Playwright's
Chromium needs a few shared libraries; `--check` names the ones that are
missing and the command that installs them (`dnf install -y nspr nss mesa-libgbm
alsa-lib` on openEuler).

## Run

Everything below runs as root, from `e2e/`, with no environment variable on a
host prepared with the defaults: the fixtures and `prepare.py` agree on every
path, the browser location is filled in by the suite itself, and the service
runs on the interpreter that runs pytest. With a non-default `RC_E2E_HOME`,
export it for the run as well.

### Full sequence on a new host

```
git clone https://github.com/XunliYang/integration-test.git
cd integration-test && git checkout e2e-registry-center
python e2e/registry-center/prepare.py --check           # what is missing
sudo python e2e/registry-center/prepare.py               # fetch, unpack, configure
cd e2e
sudo ./.venv/bin/python -m pytest registry-center
```

`prepare.py --check` exits non-zero and names what is missing. If it reports
system libraries for the browser step, install them with the `dnf` command it
prints and run it again.

### Full run with the report artifact

```
cd e2e
sudo ./.venv/bin/python -m pytest registry-center \
  --junitxml=.test-output/26-winter-registry-center/junit.xml
```

Takes about six minutes and leaves no process behind. Expected on the commit
under test: 40 passed, 4 failed (see "Reading the result"), 1 skipped.

The options are set in `pytest.ini` (`-v --tb=short -p no:cacheprovider -p
no:logging -rs`), so the command needs none of them.

### What a run prints and leaves

Every case shows on the terminal as it runs, in the manner of
`e2e/openan-installation`:

```
test_heartbeat.py::test_heartbeat_001_...
[15:28:11] [ 33%] START test_heartbeat.py::test_heartbeat_001_...
test_heartbeat.py::test_heartbeat_001_... PASSED [ 33%]
[15:28:14] END   test_heartbeat.py::test_heartbeat_001_...
```

and the session opens and closes with a `TEST SESSION START` banner and a
`TEST SESSION END  elapsed=… collected=… passed=… failed=… errored=… skipped=…`
line. The same lines, plus the skip reasons, are appended to a run log, and
the service log of every failed case is kept next to it:

| Path | Content |
|------|---------|
| `e2e/evidence/registry-center/test-run.log` | the whole session, one line per event; appended to across runs |
| `e2e/evidence/registry-center/<file>-<case>-registry.log` | stdout/stderr of the service processes of a failed case |
| `e2e/.test-output/26-winter-registry-center/junit.xml` | machine-readable result, when `--junitxml` is given |

`evidence/` and `.test-output/` are not committed.

### One subject

```
cd e2e
sudo ./.venv/bin/python -m pytest registry-center/test_heartbeat.py
```

| File | Subject | Cases |
|------|---------|-------|
| `test_db_adaptation.py` | persistence backends: file, SQLite, PostgreSQL, MySQL, GaussDB | 7 |
| `test_third_party_db.py` | customer-managed PostgreSQL, MySQL, Milvus | 8 |
| `test_heartbeat.py` | agent heartbeat, health states, change feed | 7 |
| `test_semantic_search.py` | semantic selection through the service | 6 |
| `test_knowledge_graph.py` | graph routes on Neo4j | 8 |
| `test_mgmt_frontend.py` | management app in a headless browser | 8 |
| `test_harness_smoke.py`, `test_harness_sql_smoke.py` | the harness itself | 2 |

The counts include three recorded-behaviour cases that live in the subject
files (`test_third_party_db_004b`, `test_knowledge_graph_004b`,
`test_frontend_006b`) and are not in the case table.

### One case

```
cd e2e
sudo ./.venv/bin/python -m pytest \
  registry-center/test_db_adaptation.py::test_db_adaptation_002_mysql_backend_stores_and_serves_cards
```

Find the function for a case ID: the ID is the first line of the function's
docstring.

```
grep -rn "FIT-registry-center-<module>-<number>\]" registry-center/*.py
```

### Non-default locations

`prepare.py` and the suite read the same variables, so export them for both:

```
export RC_E2E_HOME=/data/rc-e2e      # src/, neo4j/, jre/, pw-browsers/, downloads/
export RC_PG_HOME=/data/rc-pg RC_MYSQL_HOME=/data/rc-mysql   # both must be reachable by nobody
export RC_NEO4J_HOME=... RC_JAVA_HOME=... RC_WEB_DIST=... RC_VENV=...   # individual overrides
```

### Secrets

The suite reads the process environment only; it does not load a `.env` file.
The credentials it needs are all created by the fixtures for loopback-only
servers and have test defaults. To change one, export it before the run:

```
export RC_MYSQL_PASSWORD=...      # user the MySQL fixture creates
```

Real credentials belong in a `.env` that is not committed; load it with
`set -a; . .env; set +a` before `pytest`.

## Reading the result

| Test | Meaning |
|------|---------|
| `PASSED` | the contract in the case table holds |
| `FAILED` for `*004b`, `test_frontend_006b`, `test_frontend_006_*load_error` | recorded product behaviour that contradicts a documented contract; expected to fail until the product changes (see the test report under `docs/reports/26-winter/rc-0/`) |
| `SKIPPED` | a prerequisite is missing, or the case has no server available (`-rs` prints the reason) |

The GaussDB case is skipped: there is no GaussDB build that runs without a
server or a container runtime.

## What the fixtures write

| Path | Written by |
|------|-----------|
| `/opt/rc-pg/data`, `/opt/rc-pg/run` | PostgreSQL fixture |
| `/opt/rc-mysql/data`, `/opt/rc-mysql/run` | MySQL fixture |
| `$RC_NEO4J_HOME/{data,logs,plugins}` | Neo4j fixture |
| a per-case directory under the pytest temporary directory | the service process |

All of it is safe to delete between runs except the PostgreSQL data directory,
which the fixture reuses.
