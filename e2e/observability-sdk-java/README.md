# Observability SDK Java E2E

JUnit 5 integration tests for the OpenAN Observability SDK for Java
(`net.openan:observability-sdk`). The suite verifies that Trace, Metric, and
Log signals produced by the SDK are correctly emitted with expected names,
values, statuses, and attributes using in-memory exporters
(`InMemorySpanExporter`, `InMemoryMetricReader`, `InMemoryLogRecordExporter`).
Negative cases assert that invalid signals produce no exporter output.

## Prerequisites

The harness pins `obs.sdk.version=1.0.0`, `otel.version=1.69.0` and Log4j2 Core `2.26.1`.
Install the 1.0.0 core and adapters from the source reactor:

```bash
cd observability-sdk-java
mvn -B -ntp -DskipTests -Drevision=1.0.0 install
```

## Run

```bash
mvn -f e2e/observability-sdk-java/pom.xml test
```

The 1.0.0 suite uses in-memory OpenTelemetry providers injected through the `Observability` API; no Collector is required.

## 53 FIT cases across 10 test classes.

What the Tests Verify

- Signal creation: trace spans, metrics, and log records are emitted with
  correct names, statuses, and attributes (verified via in-memory exporters)
- Negative cases: unknown signal names and missing required attributes produce
  no exporter output
- Credential redaction: URL attributes with embedded credentials are redacted
- OTLP config: gRPC/HTTP protocol, custom headers, export timeout
- Runtime config: setEnabled toggle, updateExporters hot-swap
- W3C propagation: traceparent inject/extract
- Log4j2 bridge: class loadability and create method reflection

## Case Inventory

| Case ID Range | Test Class | Topic |
|---|---|---|
| FIT-observability-sdk-java-signal-export-001~008 | `SignalExportTest` | Trace/Metric/Log export |
| FIT-observability-sdk-java-a2at-coverage-001~006 | `A2ATSignalCoverageTest` | A2A/A2A-T operations |
| FIT-observability-sdk-java-workflow-001~004 | `WorkflowSignalTest` | Workflow signals |
| FIT-observability-sdk-java-agent-001~003 | `AgentSignalTest` | Agent signals |
| FIT-observability-sdk-java-otlp-config-001~005 | `OtlpExportConfigTest` | OTLP config |
| FIT-observability-sdk-java-runtime-config-001~002 | `RuntimeConfigTest` | Runtime config |
| FIT-observability-sdk-java-validation-001~003 | `SignalValidationTest` | Signal validation |
| FIT-observability-sdk-java-propagation-001~002 | `TraceContextPropagationTest` | W3C propagation |
| FIT-observability-sdk-java-log4j2-001~003 | `Log4j2BridgeTest` | Log4j2 bridge |
| FIT-observability-sdk-java-metric-coverage-001~011 | `SupplementaryCoverageTest` | All 18 metrics |
| FIT-observability-sdk-java-trace-coverage-001~003 | `SupplementaryCoverageTest` | Missing traces |
| FIT-observability-sdk-java-api-coverage-001~003 | `SupplementaryCoverageTest` | Missing API methods |
