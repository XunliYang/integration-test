# Workflow Engine SDK Java Test Report

> Version: v1.0 | Date: 2026-12-17 | Prepared by: Integration Testing WG | Review status: Pending review
> Related test plan: workflow-engine-sdk-test-plan.md
> Version milestone: `26-winter`

---

## 1. Test Overview

### 1.1 Test Objects and Versions

| Component | Repository | Version under test | Notes |
|------|------|---------------------------|------|
| Workflow Engine SDK Java | `workflow-engine-sdk-java` | `1.0.0` artifacts built from main `a05b41a714` (`-Drevision=1.0.0`; tag `v1.0.0` pending at test time) | FIT + DFX/DFC |
| Workflow Engine samples | `workflow-engine-sdk-java` | `1.0.0` installed locally from the same revision | Test-scope dependency of the Java harness; the samples module is not published to Maven Central |
| Workflow Engine SDK Python | `workflow-engine-sdk-python` | `workflow-exec-engine` `1.0.0` | Python side of DFX-001 and DFX-003 probes |
| Orchestration Center | `orchestration-center` | WSL build `5d4778e`; a disposable file-mode center from the same source for DFX-002 | Real PSOP, reporting, replay and deterministic ranking |
| Registry Center | `registry-center` | WSL build `2e20b2b` | Published deterministic Task-T fixture for FIT-001 |

The Java harness pins `workflow.sdk.version=1.0.0`. At test time the tag had not yet been pushed; the 1.0.0 artifacts were built/installed locally from main `a05b41a714`.

### 1.2 Test Scope

This report covers the Java-side FIT cases (`FIT-workflow-engine-sdk-java-host-execution-001` … `-003`) and the three cross-language compatibility cases (`DFX-workflow-engine-sdk-compatibility-001` … `-003`) in `e2e/workflow-engine-sdk-java/`. Live Python FIT and the complete feature-level test report remain tracked by integration-test#13.

### 1.3 Test Environment

| Item | Value |
|------|------|
| Host | Windows + WSL Ubuntu 24.04 |
| JDK | 17.0.21 (`/home/zhoujie/apps/jdk`) |
| Maven | 3.9.16 |
| Python | 3.12.3, `workflow-exec-engine` 1.0.0 |
| Java SDK | `net.openan.workflow.sdk:workflow-engine:1.0.0` from main `a05b41a714` |
| Observability SDK | `net.openan:observability-sdk:1.0.0` |
| Orchestration Center | HTTPS `https://127.0.0.1:5001` (WSL build `5d4778e`); disposable file-mode center for DFX-002 |
| Registry Center | HTTPS `https://127.0.0.1:5000` (WSL build `2e20b2b`) |
| Deterministic Task-T fixture | Published test card for FIT-001; returns the fixed reply `fit-java-fixture-reply` |
| Test date | 2026-12-17 |

FIT-002 and FIT-003 use the test's own loopback A2A-T peers. DFX-001 and DFX-003 use the Python 1.0.0 SDK through `E2E_DFX_PYTHON`. DFX-002 requires a clean Center with deterministic ranking for the Workbench fixture intents; a disposable file-mode Center was started from the same source with the deterministic chat model used by the integration-test framework.

### 1.4 Execution

From `e2e/workflow-engine-sdk-java/` with the deployment environment and TLS trust store configured, the Java harness was run with:

```bash
mvn -B -ntp -Dmaven.repo.local=<local-repo> \
  -DargLine="-Djavax.net.ssl.trustStore=<fit-truststore.p12> -Djavax.net.ssl.trustStorePassword=changeit" \
  -Dtest=JavaHostExecutionTest,WorkbenchCenterCompatibilityTest test
```

Observed result:

```text
Tests run: 5, Failures: 0, Errors: 0, Skipped: 0 -- JavaHostExecutionTest
Tests run: 1, Failures: 0, Errors: 0, Skipped: 0 -- WorkbenchCenterCompatibilityTest
Tests run: 6, Failures: 0, Errors: 0, Skipped: 0
BUILD SUCCESS
```

The Java SDK and samples from `a05b41a714` were installed locally as `1.0.0` before the run.

---

## 2. Case Execution Results

### 2.1 Overall Data

| Metric | Value |
|------|------|
| Planned Java FIT cases | 3 |
| Planned Java DFX/DFC cases | 3 |
| Executed | 6 |
| Passed | 6 |
| Failed | 0 |
| Skipped | 0 |
| Pass rate | 100% |

### 2.2 Case Results

| Case | Layer | Priority | Result | Evidence |
|------|------|------|------|------|
| `FIT-workflow-engine-sdk-java-host-execution-001` | FIT | P0 | Pass | Loads a published PSOP, runs one remote Task-T step and one local step, checks the replay record and cleans up |
| `FIT-workflow-engine-sdk-java-host-execution-002` | FIT | P1 | Pass | Reporting outage recovery, cancellation and terminal outcome |
| `FIT-workflow-engine-sdk-java-host-execution-003` | FIT | P1 | Pass | Parallel branches, separate latches and one local join with both results |
| `DFX-workflow-engine-sdk-compatibility-001` | DFX/DFC | P0 | Pass | Java and Python 1.0.0 report equivalent lifecycles; replay/idempotency/conflict checks pass |
| `DFX-workflow-engine-sdk-compatibility-002` | DFX/DFC | P1 | Pass | Workbench chooses the declared local host from the deterministic ranking fixture and reports a successful run |
| `DFX-workflow-engine-sdk-compatibility-003` | DFX/DFC | P1 | Pass | Python/Java raw-history field mapping, invalid-DAG reasons and `task_response` shape recorded |

### 2.3 Failed Case List

None.

---

## 3. Defect Statistics

No Java 1.0.0 FIT/DFX defect was recorded in this run. One environment note: the shared WSL Center contains unrelated PSOPs, so DFX-002's top-3 ranking assertion cannot use it; the test was run against a disposable deterministic Center and passed. This is a fixture requirement documented in the Java harness README, not a product defect.

---

## 4. Coverage and Traceability

- Java FIT rows: `testcases-workflow-engine-sdk.csv`, cases `FIT-workflow-engine-sdk-java-host-execution-001` … `-003`.
- DFX/DFC rows: `testcases-workflow-engine-sdk-dfx.csv`, cases `DFX-workflow-engine-sdk-compatibility-001` … `-003`.
- Verification-source line anchors were refreshed against `workflow-engine-sdk-java` main `a05b41a714` for the Java rows.
- Test code: `e2e/workflow-engine-sdk-java/`.

---

## 5. Conclusions and Recommendations

- The Java FIT/DFX/DFC portion for workflow-engine 1.0.0 is green: 6/6 Java tests passed on 2026-12-17.
- The Java harness and the Java case-table baseline are now aligned to workflow-engine `1.0.0`.
- The overall feature issue integration-test#13 remains open for the live Python FIT, final source-line anchor refresh for Python rows, and integration-test review/sign-off; this report does not claim the Python live FIT result.
- Review/sign-off remains pending with Integration Testing WG.
