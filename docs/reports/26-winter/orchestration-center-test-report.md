# Orchestration Center Test Report

> Version: v1.0 | Date: 2026-12-17 | Prepared by: Integration Testing WG | Review status: Pending WG review
> Related test plan: [orchestration-center-test-plan.md](../../plans/26-winter/orchestration-center-test-plan.md) (v0.8) | Version milestone: `26-winter`
> Tracking issue: [integration-test#11](https://github.com/project-openan/integration-test/issues/11)

---

## 1. Test Overview

### 1.1 Test Objects and Versions

| Component | Repository | Version under test | Notes |
|------|------|---------------------------|------|
| Orchestration Center | `orchestration-center` | main `5d4778e2` (includes #240, #248, #250) | file-mode live deployment on 127.0.0.1:5001 |
| Registry Center | `registry-center` | main `2e20b2be` (includes #132) | live deployment on 127.0.0.1:5000, approval disabled for role/FIT flow |
| Host samples / role pilot | `orchestration-center` | `samples.role_pilot.technical_server` on 18991/18992 | started by the E2E session fixture |
| Model stub | `e2e/orchestration-center/fixtures/models-stub.yaml` | stub on 18993 (`LLM_CHAT_API_KEY` wired) | deterministic generation cases |

### 1.2 Test Scope

The FIT scope follows the plan: 47 cases (`testcases-orchestration-center.csv`, P0 5 / P1 34 / P2 8), which the pytest package collects as 89 invocations because of parameterized profiles. Scope covers sandbox verification, execution observation/replay, PSOP revisions, signed dispatch, solution packages, role catalog, workflow generation/query, channels and configuration profiles. The module-internal unit tests stay in the `orchestration-center` repository.

### 1.3 Test Environment

| Item | Value |
|----|------|
| Deployment mode | WSL Ubuntu 24.04, native services, loopback only |
| Orchestration Center | file persistence (main profile), `deployment_environment=testing`, `role_execution_mode=pilot` |
| Registry Center | MySQL persistence on 3306; `owner.identity.mode=token`; `agent_approval_enabled=false` |
| Test database | PostgreSQL 16.16 (5432), MySQL 8.0 (3306) for profile/storage cases; openGauss 5.0 (5433) available |
| LLM dependency | deterministic model stub on 18993; endpoint key injected via `LLM_CHAT_API_KEY` |
| Other services | Neo4j 5.26, Milvus Lite, mockagent gateway |

### 1.4 Execution Period and Personnel

| Item | Content |
|----|------|
| Execution period | 2026-12-17 |
| Executor / Test owner | Integration Testing WG |

---

## 2. Case Execution Results

### 2.1 Overall Data

| Metric | Value | Target | Met |
|------|------|------|---------|
| Planned cases | 47 (89 pytest invocations) | — | — |
| Case execution rate | 84/89 invocations passed; 5 skipped (see 2.4) | =100% | partially |
| Case pass rate (overall) | 100% of executed (84/84) | FIT >=95% | Yes |
| P0 pass rate | 100% | =100% | Yes |
| P1 pass rate | 100% | =100% | Yes |
| Failed cases | 0 | — | Yes |

### 2.2 Layered Results

| Layer | Executed | Passed | Pass rate | Notes |
|------|--------|------|--------|------|
| FIT (orchestration-center package) | 84 | 84 | 100% | 5 environment-gated skips listed below |
| Role delivery suites (module unit tests) | 193 | 193 | 100% | run on main; see issue #10 closure |

### 2.3 Automation and Execution Layer Statistics

| Metric | Value |
|------|------|
| Automation rate (P0/P1 require 100%) | 100% of executed P0/P1; 5 skips are environment-gated |
| Executed suites | `e2e/orchestration-center` (89 invocations) |
| Command | `pytest -c e2e/pytest.ini e2e/orchestration-center -q` in a clean WSL venv |

### 2.4 Skipped Cases

| Case / test | Reason | Follow-up |
|------|------|------|
| `test_api_channel_contracts.py::test_card_management_uses_admin_session_and_preserves_registry_key` | requires a disposable SQL Center with normal account self-registration | SQL-mode profile run; not available in the single file-mode deployment used for this run |
| `test_execution_observation.py::test_execution_observation_004_dual_source_scoping` | dual-source credentials (`OPENAN_EXECUTION_TOKEN_A/SOURCE_A/B`) incomplete; center not run with `OPENAN_EXECUTION_HOSTS` pinned entries | needs a multi-source configured Center |
| `test_api_channel_contracts.py::test_scoped_ingest_dedup_and_psop_isolation` | `E2E_OBSERVATION_A_PSOP` not provided | same multi-source Center setup |
| `test_sandbox_verify.py::test_sandbox_verify_009_empty_registry_lists_empty_collection` | needs an empty test registry | requires a separate disposable Registry |
| `test_sandbox_verify.py::test_sandbox_verify_010_no_registered_cards_rejects_dry_run` | needs an empty test registry | same |

### 2.5 Defects Found and Fixed During Execution

| Item | Change | Status |
|------|------|------|
| Role pilot dispatch to an authenticated Registry | test host driver now injects a Registry card provider carrying `REGISTRY_ACCESS_TOKEN`; center dispatch proof key wired | verified by `role-execution-001` passing |
| Protocol / config gaps (role keys, model stub, dispatch key, file-mode source snapshot) | environment/config only | no product code changed except the two items above |

---

## 3. Round-trip and Configuration Verification

- Role execution: `test_role_execution_001_preview_mismatch_then_confirmed_run` passed end to end (preview, stale fingerprint refusal, fresh confirmation, one host dispatch, terminal record verification).
- TLS/profile tests: `test_tls_reporting_profiles.py` and `test_workflow_generation_profiles.py` passed with the clean source snapshot (a tracked `etc/ssl` directory is required by the start-up permission check; the test snapshot provides it).
- Generation/query with the deterministic model stub: `test_workflow_generation.py`, `test_workflow_query.py` and `test_api_channel.py` passed once `LLM_CONFIG_FILE` and `LLM_CHAT_API_KEY` were wired to the stub.
- Rate limiting: default per-IP limits (50/s) caused a false 429 in `workflow_template-001`; the E2E deployment profile raises `flowcontrol.ratelimit.*` (and the registry equivalents) for the full-suite run.

---

## 4. Conclusion

The orchestration-center FIT suite passes 84/84 executed invocations with 0 failures; 5 environment-gated skips remain and are listed above with the required profile. The role-execution and generation paths are covered end to end on the v1.2.0 stack. Recommendation: **FIT pass** for this scope; the five profile-dependent cases need a separate multi-profile environment before a 100% no-skip claim.
