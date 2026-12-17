# Workflow Engine SDK Test Report

> Version: v1.0 | Date: 2026-12-17 | Prepared by: Integration Testing WG | Review status: Pending review
> Related test plan: [workflow-engine-sdk-test-plan.md](../../plans/26-winter/workflow-engine-sdk-test-plan.md)
> Version milestone: `26-winter`

---

## 1. Test Overview

### 1.1 Test Objects and Versions

| Component | Repository | Version under test | Notes |
|------|------|---------------------------|------|
| Workflow Engine SDK Python | `workflow-engine-sdk-python` | `workflow-exec-engine` 1.0.0 (tag `v1.0.0`, `b418ca81`) | FIT + UT (module repo); source anchors refreshed to the 1.0.0 layout |
| Workflow Engine SDK Java | `workflow-engine-sdk-java` | 1.0.0 artifacts built from main `a05b41a714` (`-Drevision=1.0.0`; tag `v1.0.0` pending at test time) | FIT + DFX/DFC; details in the Java report |
| Orchestration Center | `orchestration-center` | WSL build `5d4778e`; test-owned disposable file-mode Center from the same source for Python live FIT and Java DFX-002 | Real center reporting/replay, `/execute`, deterministic ranking, account scope |
| Registry Center | `registry-center` | WSL build `2e20b2b` | AgentCard registration/fixture cards |
| mockagent gateway | `openan-demo/mockagent` | WSL gateway at `:9300` | Real-wire Task-T fixture for Python dispatch cases |
| Observability SDK | `observability-sdk-java` | 1.0.0 | Dependency baseline used by workflow-engine 1.0.0 |

### 1.2 Test Scope

- Python FIT: 35 case-table rows over `dag-execution`, `task-dispatch`, `state-sync` and `result-callback`; the suite runs 36 test invocations because one case is parameterized (`artifact` / `message`).
- Java FIT: 3 host-execution cases.
- DFX/DFC: 3 cross-language compatibility cases.
- Total: 38 FIT cases + 3 DFX/DFC cases; 42 test invocations (Python 36 + Java 6).

The Java-only details and the deterministic-ranking Center note are in [workflow-engine-sdk-java-test-report.md](workflow-engine-sdk-java-test-report.md).

### 1.3 Test Environment

| Item | Value |
|------|------|
| Host | Windows + WSL Ubuntu 24.04 |
| Python | 3.12.3 with `workflow-exec-engine` 1.0.0 |
| Java | JDK 17.0.21 (`/home/zhoujie/apps/jdk`), Maven 3.9.16 |
| Center | Test-owned disposable file-mode Center started from `orchestration-center` main `5d4778e`; Java FIT also used the WSL Center |
| Registry | WSL `registry-center` `2e20b2b`, loopback HTTPS, test token |
| Python fixture setup | `MOCKAGENT_SEED_CARDS` from the mockagent gateway cards; PostgreSQL `fit_e2e` database for `state-sync-013`; `OC_REPO_PATH` / `OC_DRIVER_PYTHON` for test-owned Centers; `REGISTRY_ACCESS_TOKEN` on the disposable Center so `/execute` can read the test-owned host card |
| Java fixture setup | Published deterministic Task-T fixture; WSL truststore; disposable deterministic-ranking Center for DFX-002 |
| Test date | 2026-12-17 |

### 1.4 Execution

Python live FIT:

```bash
python -m pytest -c e2e/workflow-engine-sdk-python/pytest.ini \
  e2e/workflow-engine-sdk-python -m "smoke or full" -q --tb=short
```

Observed result: `36 passed in 92.75s`.

The test-owned disposable Center sets `flowcontrol.ratelimit.login=1000` because the suite performs many logins in one run; this is a test-fixture setting, not a product change. PostgreSQL is used only for the two-Center scope case and its database is created/dropped by the fixture.

Java run: `JavaHostExecutionTest` 5 passed and `WorkbenchCenterCompatibilityTest` 1 passed → 6 passed, 0 failures, 0 skips.

---

## 2. Case Execution Results

### 2.1 Overall Data

| Metric | Value |
|------|------|
| Planned FIT cases | 38 (Python 35 + Java 3) |
| Planned DFX/DFC cases | 3 |
| Executed cases | 41 |
| Passed cases | 41 |
| Executed test invocations | 42 (Python 36 + Java 6) |
| Passed test invocations | 42 |
| Failed | 0 |
| Skipped | 0 |
| Pass rate | 100% |

### 2.2 Layered Results

| Layer | Cases | Test invocations | Passed | Pass rate |
|------|------|------|------|------|
| Python FIT | 35 | 36 | 36 | 100% |
| Java FIT | 3 | 3 | 3 | 100% |
| Java DFX/DFC | 3 | 3 | 3 | 100% |

### 2.3 Failed Case List

None.

---

## 3. Defect Statistics

No new workflow-engine 1.0.0 defect was recorded in this run. Two environment-only observations are recorded for reproducibility:

1. The shared WSL Center has unrelated PSOPs; Java DFX-002's ranking assertion uses a test-owned deterministic-ranking Center.
2. The Python suite performs many logins; the disposable test Center raises `flowcontrol.ratelimit.login` to 1000. With the default limit, a reporting-failure case hit HTTP 429; no product behavior changed.

---

## 4. Coverage and Traceability

- Python FIT rows and their verification anchors are in `testcases-workflow-engine-sdk.csv`; Python anchors are mapped to the 1.0.0 layout (`tests/`, `workflow_engine/observation/`, `_sensitive_data.py`, `docs/DESIGN.md`).
- Java FIT and DFX/DFC rows are in `testcases-workflow-engine-sdk.csv` and `testcases-workflow-engine-sdk-dfx.csv`; Java anchors were refreshed to main `a05b41a714`.
- Test code: `e2e/workflow-engine-sdk-python/`, `e2e/workflow-engine-sdk-java/`.

---

## 5. Conclusions and Recommendations

- All 38 FIT cases and all 3 DFX/DFC cases passed for workflow-engine 1.0.0: 42/42 test invocations, 0 failures, 0 skips.
- The Python live FIT is complete and the Java FIT/DFX evidence is on integration-test main.
- FIT exit criteria (overall pass rate ≥ 95%, P0/P1 100%, 0 attribute defects) are met by this run; Integration Testing WG review/sign-off remains pending.
- Release of workflow-engine 1.0.0 still requires its `v1.0.0` tag/release workflow to be run; this report does not itself create the tag.
