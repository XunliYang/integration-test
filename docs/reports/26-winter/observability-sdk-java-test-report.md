# Observability SDK Java Test Report

> Version: v3.0 | Date: 2026-12-17 | Prepared by: Integration Testing WG | Review status: Pending review
> Related test plan: observability-sdk-java-test-plan.md
> Version milestone: `26-winter`

---

## 1. Test Overview

### 1.1 Test Objects and Versions

| Component | Repository | Version under test | Notes |
|------|------|---------------------------|------|
| Observability SDK Java | `observability-sdk-java` | 1.0.0 | Core SDK: signal creation, validation, OTLP export |
| Log4j2 Bridge | `observability-sdk-java/observability-sdk-log4j2` | 1.0.0 | Log4j2 appender bridge |

### 1.2 Test Scope

53 FIT cases executed against observability-sdk-java 1.0.0 (OpenTelemetry 1.69.0, Log4j2 2.26.1). Tests inject in-memory OpenTelemetry providers through the `Observability` API and use InMemorySpanExporter, InMemoryMetricReader, and InMemoryLogRecordExporter to verify that signals are actually emitted with correct names, values, statuses, and attributes. Negative cases assert that rejected signals produce no exporter output. The redaction case enables opt-in redaction.

### 1.3 Test Environment

| Item | Value |
|----|------|
| JDK version | 17.0.20 |
| Maven version | 3.9.16 |
| OTel Collector | Not running (tests use in-memory exporters, not OTLP export) |
| Storage stack | Not required (in-memory exporters verify signal emission directly) |

---

## 2. Case Execution Results

### 2.1 Overall Data

| Metric | Value | Target | Met |
|------|------|------|---------|
| Number of planned cases | 53 | - | - |
| Case execution rate | 100% | =100% | Yes |
| Case pass rate (overall) | 100% | FIT >=95% | Yes |
| P0 pass rate | 100% | =100% | Yes |
| P1 pass rate | 100% | =100% | Yes |
| P2 pass rate | 100% | >=80% | Yes |

### 2.2 Layered Results

| Layer | Executed | Passed | Pass rate | Notes |
|------|--------|------|--------|------|
| FIT | 53 | 53 | 100% | All tests passed |
| SIT | 0 | - | - | Not applicable |

### 2.3 Automation and Execution Layer Statistics

| Metric | Value |
|------|------|
| Automation rate (P0/P1) | 100% |
| Number of smoke / full cases | 10 smoke / 43 full |
| Number of cases marked skip-temporarily | 0 |

### 2.4 Failed Case List

None. All 53 tests passed.

---

## 3. Defect Statistics

None. 0 defects found.

---

## 4. Coverage

| Metric | Value | Target | Met |
|------|------|------|---------|
| YAML metric ID coverage | 18/18 (100%) | 100% | Yes |
| YAML trace name coverage | 19/19 (100%) | 100% | Yes |
| Public API method coverage | 23/23 (100%) | 100% | Yes |
| In-memory exporter assertions | 53/53 (100%) | 100% | Yes |
| Negative case assertions (0 spans) | 2/2 | - | Yes |

### Assertion Types Used

- Span count assertions (assertEquals on InMemorySpanExporter size)
- Span name assertions (assertEquals on span.getName())
- Span status assertions (assertEquals on StatusCode.ERROR/OK)
- Metric presence assertions (assertFalse on metricReader.getMetrics().isEmpty())
- Log record presence assertions (assertFalse on logExporter.isEmpty())
- Credential redaction assertions (assertFalse on urlVal.contains("user:secret"))
- Negative case assertions (assertFalse on hasUnknown/hasTaskT - rejected signals produce no output)
- flush() return value assertions (assertTrue/assertFalse based on endpoint reachability)
- isEnabled() state assertions (assertTrue/assertFalse)

---

## 5. Conclusions and Recommendations

- [x] Meets FIT exit criteria (Framework 8.2)

> 1.0.0 re-run: the e2e harness was updated for 1.0.0 (JUnit tag/import fixes, in-memory provider injection, authorization signal names, notification/management attribute scopes). All 53 cases passed on 2026-12-17; review/sign-off remains pending.

**Conclusions**: The observability-sdk-java FIT suite uses in-memory exporters
to verify that the SDK actually emits signals with correct names, statuses,
attributes, and values. Negative cases verify that invalid signals produce no
output. All 53 cases passed with 0 defects.

---

## 6. Review Record

| Item | Content |
|----|------|
| Review date | Pending |
| Attendees | Pending (Integration Testing WG) |
| Sign-off | Pending |

---

## Appendix

- Test plan: `docs/plans/26-winter/observability-sdk-java-test-plan.md`
- Case CSV: `docs/plans/26-winter/testcases-observability-sdk-java.csv`
- Test code: `e2e/observability-sdk-java/`
- Run command: `mvn -f e2e/observability-sdk-java/pom.xml test`
