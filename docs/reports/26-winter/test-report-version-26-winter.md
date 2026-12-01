# OpenAN 26-winter Version-level Test Report

> Version: 26-winter | Date: 2026-11-30 | Prepared by: OpenAN-QA-Lead | Review status: Pending review
> Components: openan-portal · orchestration-center · workflow-engine-sdk
> Archive path: `docs/reports/26-winter/`

---

## 1. Executive Summary

Three-component integration test on the real OpenAN 26-winter deployment (KIND cluster, Helm release `openan` v0.1.0, namespace `openan`).

| Component | Planned | Passed | Failed | NOT RUN (env gap) | Pass rate (executed) |
|------|------|------|------|------|------|
| orchestration-center | 14 | 14 | 0 | 0 | **100%** |
| workflow-engine-sdk | 28 | 26 | 0 | 2 | **100%** |
| openan-portal | 28 | 11 | 10 | 7 | **61.1%** |
| **Total** | **70** | **51** | **10** | **9** | **83.6%** |

- **Confirmed product defects: 0** (P0/P1/P2).
- The 10 portal "failures" are **test-automation defects** (Playwright API misuse, selectors mismatched against the deployed build, AgentCard fixture isolation, login-flow state pollution) — not confirmed product bugs.
- orchestration-center and workflow-engine-sdk meet FIT exit criteria (modulo 2 env-gap NOT RUN in the SDK).

## 2. Component Reports

| Component | Report |
|------|------|
| orchestration-center | [test-report-orchestration-center.md](test-report-orchestration-center.md) |
| workflow-engine-sdk | [test-report-workflow-engine-sdk.md](test-report-workflow-engine-sdk.md) |
| openan-portal | [test-report-openan-portal.md](test-report-openan-portal.md) |

## 3. Environment Preparation (per user authorization)

- **Test DB admin password reset**: reset `admin` password in the `orchestration_center.users` table (bcrypt) so the portal/OC login works for FIT execution. Value [REDACTED].
- **mockagent deployment**: registered `fault-diagnosis-stub` mockagent AgentCards (org `fit-oc-sandbox`) and ran the mockagent gateway (port 9300) for remote-task SDK cases.
- **Registry integration credential**: rebuilt the `openan-rc-credentials` Secret `integration_credentials.conf` (vendor credential) for AgentCard registration in the test environment.
- **Registry signature validation**: set `REGISTRY_SIGNATURE_VALIDATION_ENABLED=false` in `registry-center-config` so unsigned fixture cards can be registered (sandbox/portal functionality under test is independent of card-signing validation).

## 4. Evidence

| Artifact | Path |
|------|------|
| orchestration-center JUnit | `e2e/evidence/orchestration-center-junit.xml` |
| workflow-engine-sdk JUnit | `e2e/evidence/workflow-engine-sdk-junit.xml` |
| portal screenshots | `e2e-frontend/e2e/evidence/*.png` (7) |
| automation code | `e2e/orchestration-center/`, `e2e/workflow-engine-sdk/`, `e2e-frontend/openan-portal/` |

## 5. Recommendations

1. **Go** for orchestration-center (14/14) and workflow-engine-sdk (26/26 executed) — no defects, pending risk acceptance of the 2 SDK env-gap NOT RUN cases.
2. **Remediate the portal test suite** (`e2e-frontend/openan-portal/*.spec.ts`) before Go for openan-portal: fix selectors against the deployed build, fix AgentCard fixture isolation, and re-run the login-flow cases in isolation to confirm no real session defect.
3. Provision observation/host-runtime endpoints to unblock the 2 SDK NOT RUN cases (state-sync-004 / state-sync-007).
