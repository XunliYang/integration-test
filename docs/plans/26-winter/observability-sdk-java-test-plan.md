# Observability SDK Java Test Plan

> Version: v1.1 | Date: 2026-12-17 | Author: Integration Testing WG | Review status: Pending review
> Related feature proposal: https://github.com/project-openan/observability-sdk-java
> Version milestone: `26-winter`
> Archive path: `docs/plans/26-winter/`

---

## 1. Overview

### 1.1 Purpose

Verify that the OpenAN Observability SDK for Java (`net.openan:observability-sdk` 1.0.0) correctly produces Trace, Metric, and Log signals across the A2A/A2A-T, Workflow, and Agent domains, and that all public API methods function per the YAML signal definitions. The suite validates signal creation, attribute validation, OTLP export configuration, runtime reconfiguration, W3C trace-context propagation, and the Log4j2 bridge.

### 1.2 Scope

**In scope**:

- SDK public API: `ObservabilitySdk`, `Observability`, `ObservationSpan`, `TraceContextPropagation`, `logRecord`
- All 18 YAML-defined metric IDs (a2at.yaml: 10, agent.yaml: 4, workflow.yaml: 4)
- All 19 YAML-defined trace names (16 A2A operations + workflow + step + substep prefix)
- Signal validation: unknown signal rejection, credential redaction, required-attribute enforcement
- OTLP export configuration: gRPC/HTTP protocol, custom headers, export timeout, unreachable endpoint
- Runtime configuration: setEnabled toggle, updateExporters hot-swap
- W3C Trace Context: inject/extract via `TraceContextPropagation`
- Log4j2 bridge: appender class loadability, create method reflection, general logRecord API

**Out of scope**:

- Module-level unit tests (covered by the SDK repository's own 10 JUnit test classes, 44 methods)
- Storage-backend verification (Prometheus/Jaeger/OpenSearch data arrival) — requires Docker Compose stack
- Performance/stress testing
- Cross-language SDK interoperability

### 1.3 References

| Document | Link/Path |
|------|----------|
| OpenAN Integration Testing Process and Framework | `docs/OpenAN Integration Testing Process and Framework.md` |
| SDK source code | https://github.com/project-openan/observability-sdk-java |
| YAML signal definitions | `observability-sdk-java/src/main/resources/observability/en/{a2at,agent,workflow}.yaml` |
| SDK README | `observability-sdk-java/README.md` |
| Case CSV template | `docs/templates/testcases-template.csv` |
| Test checklist | `docs/openan-test-checklist.md` |

---

## 2. Objects Under Test

| Component | Repository | Version/Build | Test Layer | Notes |
|------|------|----------|----------|------|
| Observability SDK Java | `observability-sdk-java` | 1.0.0 | FIT | Signal creation, validation, OTLP export, runtime config |
| Log4j2 Bridge | `observability-sdk-java/observability-sdk-log4j2` | 1.0.0 | FIT | Log4j2 appender bridge |

---

## 3. Test Strategy

### 3.1 Test Layers

| Layer | Executor | Scope |
|------|--------|------|
| FIT | Feature WG | SDK API correctness, signal coverage, configuration validation |

### 3.2 Test Types

- [x] Functional testing (signal creation, API contracts, attribute validation)
- [x] Exception testing (unknown signal rejection, unreachable endpoint, missing required attributes)
- [x] Protocol testing (A2A-T extension signal conformance: task-t, negotiation-t, notification-t, authorization-t)

### 3.3 Test Method

- SDK is installed to local Maven repository before running tests
- Tests use `assertDoesNotThrow` for signal creation (SDK silently rejects invalid signals without throwing)
- Tests verify API contracts (non-null returns, no exceptions) rather than exporter-level data arrival
- Storage-backed verification (Prometheus/Jaeger/OpenSearch) is optional — skipped when Collector is not running
- Deterministic assertions: all tests assert structure/status/return values, never model-generated text

### 3.4 Automation Strategy

- 100% of P0/P1 cases automated (JUnit 5)
- `execution_strategy` in CSV: `smoke` for core paths, `full` for extended coverage
- Test run command: `mvn -f e2e/observability-sdk-java/pom.xml test`

---

## 4. Test Scenarios

| Scenario ID | Scenario Description | Components | Priority | Notes |
|---------|---------|----------|--------|------|
| SCN-obs-sdk-001 | SDK starts, creates trace/metric/log signals, flushes | observability-sdk-java | P0 | Core signal creation |
| SCN-obs-sdk-002 | All 16 A2A operations + 4 extensions produce correct signals | observability-sdk-java | P0 | Protocol conformance |
| SCN-obs-sdk-003 | Workflow + step + substep signals with parent-child hierarchy | observability-sdk-java | P0 | Domain hierarchy |
| SCN-obs-sdk-004 | OTLP gRPC/HTTP export configuration and runtime reconfiguration | observability-sdk-java | P0 | Configuration |
| SCN-obs-sdk-005 | Signal validation: rejection, credential redaction, required attrs | observability-sdk-java | P1 | Validation |
| SCN-obs-sdk-006 | W3C trace-context propagation and Log4j2 bridge | observability-sdk-java | P1 | Propagation + bridge |
| SCN-obs-sdk-007 | All 18 metric IDs covered with correct dimensions | observability-sdk-java | P1 | Metric completeness |

---

## 5. Test Case Design

### 5.1 Numbering Rules

- FIT cases: `FIT-obs-sdk-<topic>-<number>`, e.g., `FIT-obs-sdk-signal-export-001`

### 5.2 Priority Definitions

| Priority | Definition | Pass Rate Requirement |
|--------|------|-----------|
| P0 | SDK startup, core signal creation, protocol conformance | 100% |
| P1 | Extended coverage, validation, configuration, propagation | 100% |
| P2 | Log4j2 bridge, general logRecord API | ≥80% |

### 5.3 Label Dimensions

Each case carries `@DisplayName` with the Case ID. CSV Notes contain: `language_profile:java`, `protocol_primitive`, `environment:offline`, `execution_strategy`, `design_method`.

### 5.4 Case Table

Cases are carried in: `docs/plans/26-winter/testcases-observability-sdk-java.csv` (53 FIT cases).

### 5.5 Coverage Achieved

| Dimension | Covered | Total | % |
|------|------|------|------|
| YAML metric IDs | 18 | 18 | 100% |
| YAML trace names | 19 | 19 | 100% |
| Public API methods | 23 | 23 | 100% |
| Attribute-name defects | 0 | — | — |

---

## 6. Test Environment and Data

### 6.1 Environment Topology

| Item | Value |
|----|------|
| Deployment mode | Offline (local Maven + JDK 17) |
| JDK version | 17.0.20 |
| Maven version | 3.9.16 |
| OTel Collector | Optional (http://127.0.0.1:4317 gRPC, :4318 HTTP) |
| Storage stack | Optional (Docker Compose: Prometheus, Jaeger, OpenSearch) |

### 6.2 Environment Variables

See `e2e/.env.template` — `OBS_*` section (9 variables).

---

## 7. Entry and Exit Criteria

| Gate | Criteria | Source |
|------|------|------|
| TRR entry | P0/P1 pass rate = 100%, SDK installed, JDK 17+ available | Framework §8.1 |
| FIT exit | Overall pass rate ≥ 95%, 0 attribute defects, review by Integration Testing WG | Framework §8.2 |

---

## 8. Defect Management

- SDK silently rejects invalid signals (no exception thrown) — tests use `assertDoesNotThrow`
- Any test failure is archived as an issue with the SDK version and signal definition reference

---

## 9. Schedule and Responsibilities

| Milestone | Date | Owner | Deliverable |
|------|------|--------|--------|
| Test plan written | 2026-12-07 | eureka-sss | This plan |
| Case CSV + test code | 2026-12-07 | eureka-sss | CSV + 10 Java test files |
| Self-test passed | 2026-12-07 | eureka-sss | 53 tests, 0 failures |
| 1.0.0 re-run | 2026-12-17 | Integration Testing WG | Harness updated for 1.0.0 APIs/signals; 53 tests, 0 failures |
| Review | Pending | Integration Testing WG | — |

---

## 10. Risks and Mitigations

| Risk | Impact | Mitigation |
|------|------|---------|
| OTel Collector not running during tests | Export warnings in logs | Tests assert API contracts, not export arrival; warnings are expected |
| SDK version mismatch | Compilation failure | pom.xml pins `obs.sdk.version=1.0.0`; install SDK before running |
| Attribute-name drift from YAML | Silent signal rejection | Verified all attribute names against YAML definitions; 0 defects |

---

## 11. Deliverables and Archive

| Deliverable | Archive Path |
|--------|---------|
| Test plan (this document) | `docs/plans/26-winter/observability-sdk-java-test-plan.md` |
| Case table CSV | `docs/plans/26-winter/testcases-observability-sdk-java.csv` |
| Test code | `e2e/observability-sdk-java/` |
| Test report | `docs/reports/26-winter/observability-sdk-java-test-report.md` |

---

## Appendix

- Test Checklist: `docs/openan-test-checklist.md`
- Framework document: `docs/OpenAN Integration Testing Process and Framework.md`
- SDK repository: https://github.com/project-openan/observability-sdk-java
