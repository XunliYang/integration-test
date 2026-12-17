# Security Test Report

> Version: v1.0 | Date: 2026-12-17 | Prepared by: Integration Testing WG | Review status: Pending WG review
> Related test plan: [security-test-plan.md](../../plans/26-winter/security-test-plan.md) (v1.0) | Version milestone: `26-winter`
> Tracking issue: [integration-test#32](https://github.com/project-openan/integration-test/issues/32)

---

## 1. Test Overview

### 1.1 Test Objects and Versions

| Component | Repository | Version under test | Notes |
|------|------|---------------------------|------|
| Registry Center | `registry-center` | main `2e20b2be` | HTTPS :5000, token identity, MySQL |
| Orchestration Center | `orchestration-center` | main `5d4778e2` | HTTPS :5001, file and MySQL profiles |
| OpenAN Portal | `openan-portal` | main after #121 (`e614d4a6`) | served by nginx :9003 |
| OpenAN Demo / Playground | `openan-demo` | release `26-winter` | findings closed (see 3.1) |

### 1.2 Scope

Cross-component security verification per the plan: TLS/mTLS transport and cookie security, JWS/ownership boundaries, authentication and authorization negative paths (registry token modes, OC session/Bearer, portal login/admin/guest), secrets handling and the roll-up of all RC-0/RC-1 security findings. Component security cases remain owned by their feature issues.

### 1.3 Environment

WSL Ubuntu 24.04 loopback stack: registry `2e20b2be`, orchestration `5d4778e2`, portal built from PR #121, MySQL 8.0, PostgreSQL 16.16, openGauss 5.0, Neo4j 5.26, Milvus Lite and Playwright Chromium. Test commands used `pytest -c e2e/pytest.ini` against this stack and the orchestration-center module unit suites.

### 1.4 Execution Period

2026-12-17 (RC-1 window close). Evidence is the executed runs recorded below.

---

## 2. Execution Results

### 2.1 Security-Relevant Automated Checks

| Area | Check | Result |
|------|------|------|
| Portal login gate and revoked session | `test_portal_shell.py::test_shell_requires_login_for_fresh_browser`, `test_revoked_cookie_cannot_restore_protected_routes` | passed (portal suite, MySQL mode 42 passed) |
| Portal guest read-only | `test_guest_entry_browses_read_only_without_session` (GET 200 / PUT 401, no session cookie) | passed |
| Portal admin boundary | `test_non_admin_cannot_open_user_menu_route_or_api` | passed (MySQL-mode center) |
| Portal admin user management + anonymous guard | `test_admin_user_management_requires_existing_session` | passed (MySQL-mode center) |
| Registry token/admin graph boundary | `test_registry_graph.py` enabled profile 7 passed / 1 skipped; owner/admin `test_registry_internal_admin.py` 4 passed | passed |
| Registry JWS / owner boundaries | `test_registry_trusted_cards.py` (resign valid card, reject tampered update, owner-only modify) | passed |
| Registry publication filtering | `test_registry_publication.py` + `test_registry_semantic.py` 6 passed | passed |
| Registry cross-listener tokens | `test_registry_channels.py` + `test_registry_integration_profiles.py` 6 passed, 2 skipped (integration vendor/reader tokens not provisioned) | partially executed |
| TLS/mTLS transport and cookie security | `test_tls_reporting_profiles.py` profiles | passed in the orchestration suite (84 passed run) |
| OC auth middleware negative paths | 101 auth/middleware/endpoint tests and 76 portal-preference/auth tests; 193 role-admission/dispatch tests | passed |
| OC file-mode password hashing, login timing, OPTIONS auth | module unit suites for findings #204/#205/#206 | passed |

### 2.2 Overall Data

| Metric | Value |
|------|------|
| Planned security cases | 12 |
| Automated checks executed | 8 case areas executed in this cycle; 4 cases rely on closed finding verification/unit evidence |
| Failures found in this cycle | 0 new open security defects |
| Open P0 security defects | 0 |
| Open P1 security defects | 0 |

---

## 3. Findings Roll-up

### 3.1 Closed Security Sub-Issues (12)

All 12 sub-issues attached to #32 are closed: high-severity openan-demo findings #43 (chart default JWT secret, root container) and #44 (playground hardcoded JWT default secret); security cases #35, #36, #37 (ODA Canvas/Helm/router authorization and JWT defaults); medium findings #205 (login username-enumeration timing), #206 (unsalted SHA-256 file-mode password), #97 (registry runtime CVEs), #56 (offline chart default DB password); low findings #204 (OPTIONS auth bypass), #55 (web security headers), #90 (portal axios/js-yaml advisories).

The tracking comment of 2026-12-17 confirms the sub-issue set is fully closed. No open security finding remains.

### 3.2 Release Security Risk Items

| Item | Status | Evidence |
|------|------|------|
| Portal dependency advisories (#90) | closed | portal PR #121 raises eslint / refreshes bundles, `npm audit --omit=dev` = 0 and full audit reduced to 2 moderate build-time findings |
| Registry dependencies (#97) | closed | dependency upgrades in registry-center with CI dependency checks |
| Orchestration auth hardening (#204/#205/#206) | closed | module unit tests + merged fixes on orchestration-center main |
| Demo JWT / Helm default secrets (#43/#44/#35/#36/#37/#56) | closed | fixes merged in openan-demo |

---

## 4. Residual Limitations

- No third-party DAST/API scanner and no SBOM artifact were provisioned for this cycle; the API-security and vulnerability-scanning scope is covered by the closed findings, the dependency-advisory fixes and CI dependency checks rather than a fresh external scan.
- The integration-listener token profiles were not fully enabled in this WSL run: `test_registry_channels` passed 6 with 2 cases skipped for missing vendor/reader tokens.
- The findings were filed and closed in the RC-0/RC-1 windows; this report consolidates the closure evidence available on 2026-12-17.

## 5. Conclusion

No open P0/P1/P2 security finding remains in the 12-item sub-issue set. The executed negative-path and boundary checks passed, and the release security exit is met for the tested scope, with the scanner/SBOM limitation recorded above. Recommendation: **security test pass**; WG sign-off recorded as pending review.
