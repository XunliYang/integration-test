# Security Test Plan (Release-Level Specialized Security Testing)

> Version: v1.0 | Date: 2026-12-17 | Author: Integration Testing WG | Review status: Pending review
> Tracking issue: [integration-test#32](https://github.com/project-openan/integration-test/issues/32) | Version milestone: `26-winter`
> Archive path: `docs/plans/26-winter/`

---

## 1. Scope

Release-level security verification for the 26-winter release, following Framework §10 and Test Checklist Chapter 2. The scope covers the components shipped in the RC builds: registry-center, orchestration-center, openan-portal, workflow-engine-sdk, a2a-t-sdk, openan-demo and openan-installation. Component-level security cases stay in the per-feature FIT/DFX tables; this plan tracks the cross-component execution, the findings roll-up and the release security exit.

In scope: TLS/mTLS transport, JWS signature validation and ownership isolation, authentication/authorization boundaries (registry token modes, OC session/Bearer, portal login/admin/guest), secrets handling, dependency advisories and the fixed security findings roll-up.

Out of scope: penetration-test style red-team exercises and a third-party DAST scan; no scanner or SBOM artifact was provisioned for this cycle. The dependency-advisory review is covered by the closed findings and the CI dependency checks.

## 2. Approach

1. **Automated negative-path checks** from the component E2E packages: unauthenticated access, wrong-role access, guest writes, revoked sessions, token-mode owner boundaries, tampered cards and disabled graph guards.
2. **TLS/profile verification**: the test-owned TLS/mTLS Center profiles and the deployed HTTPS listeners.
3. **Findings roll-up**: all security findings filed in RC-0/RC-1 are tracked as sub-issues of #32, triaged by severity and verified closed before the report is written.
4. **Dependency review**: runtime dependency advisories are tracked by the repository-level findings (#97, #90) and the CI dependency checks; the portal audit remediation is included in PR #121.
5. **Evidence**: every executed case records the command, environment and result in the security test report; closed findings are referenced with their sub-issue numbers.

## 3. Environment

| Item | Value |
|------|------|
| Controller | WSL Ubuntu 24.04, Python 3.12 test venv, Playwright Chromium |
| Registry Center | main `2e20b2be`, HTTPS :5000, token identity, MySQL persistence |
| Orchestration Center | main `5d4778e2`, HTTPS :5001, MySQL/file mode profiles |
| Portal | main after #121 (`e614d4a6`) served by nginx :9003 |
| Databases | MySQL 8.0, PostgreSQL 16.16, openGauss 5.0 (5433) |
| Other services | Neo4j 5.26, Milvus Lite, mockagent gateway, deterministic model stub |

## 4. Cases

The case table is [testcases-security.csv](testcases-security.csv) (12 cases, P0 2 / P1 8 / P2 2). Each row names the concrete automated check or the closed finding that provides the evidence.

## 5. Entry / Exit Criteria

- All security sub-issues attached to #32 are closed, or a documented workaround exists for P1 and a fix plan for any remaining P0 (none open).
- Security-relevant negative paths execute without finding a new open defect.
- A security test report is merged into `docs/reports/26-winter/`.
- Residual limitations (no third-party DAST/SBOM artifact in this cycle) are recorded in the report.
