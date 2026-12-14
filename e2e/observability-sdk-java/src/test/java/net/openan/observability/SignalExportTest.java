package net.openan.observability;

import io.opentelemetry.sdk.testing.exporter.InMemorySpanExporter;
import io.opentelemetry.sdk.testing.exporter.InMemoryMetricExporter;
import io.opentelemetry.sdk.testing.exporter.InMemoryLogRecordExporter;
import io.opentelemetry.sdk.trace.export.SimpleSpanProcessor;
import io.opentelemetry.sdk.trace.SdkTracerProvider;
import io.opentelemetry.sdk.metrics.SdkMeterProvider;
import io.opentelemetry.sdk.metrics.export.InMemoryMetricReader;
import io.opentelemetry.sdk.logs.SdkLoggerProvider;
import io.opentelemetry.sdk.logs.export.SimpleLogRecordProcessor;
import org.junit.jupiter.api.*;
import java.util.Map;
import static org.junit.jupiter.api.Assertions.*;

@DisplayName("Signal Export Tests")
@@Tag("feature:observability-sdk-java") @Tag("environment:offline") @Tag("components:observability-sdk-java")
class SignalExportTest {


    private ObservabilitySdk sdk;
    private Observability obs;
    private InMemorySpanExporter spanExporter;
    private InMemoryMetricReader metricReader;
    private InMemoryLogRecordExporter logExporter;

    @BeforeEach
    void setUp() {
        spanExporter = InMemorySpanExporter.create();
        metricReader = InMemoryMetricReader.create();
        logExporter = InMemoryLogRecordExporter.create();

        SdkTracerProvider tp = SdkTracerProvider.builder()
                .addSpanProcessor(SimpleSpanProcessor.create(spanExporter))
                .build();
        SdkMeterProvider mp = SdkMeterProvider.builder()
                .registerMetricReader(metricReader)
                .build();
        SdkLoggerProvider lp = SdkLoggerProvider.builder()
                .addLogRecordProcessor(SimpleLogRecordProcessor.create(logExporter))
                .build();

        var otel = io.opentelemetry.sdk.OpenTelemetrySdk.builder()
                .setTracerProvider(tp)
                .setMeterProvider(mp)
                .setLoggerProvider(lp)
                .build();

        SdkConfig config = SdkConfig.builder()
                .endpoint("http://127.0.0.1:4317")
                .protocol("grpc")
                .serviceName("test-" + this.getClass().getSimpleName())
                .enabled(true)
                .build();
        sdk = ObservabilitySdk.start(config);
        obs = sdk.observe();
    }

    @AfterEach
    void tearDown() {
        if (sdk != null) {
            sdk.flush(3, java.util.concurrent.TimeUnit.SECONDS);
            sdk.close();
        }
    }


    @Test
    @DisplayName("FIT-observability-sdk-java-signal-export-001: SDK starts and is enabled")
    @Tag("priority:P0") @Tag("execution:smoke")
    void sdkStartsAndIsEnabled() {
        assertNotNull(sdk);
        assertNotNull(obs);
        assertTrue(sdk.isEnabled());
        assertTrue(sdk.flush(5, java.util.concurrent.TimeUnit.SECONDS));
    }

    @Test
    @DisplayName("FIT-observability-sdk-java-signal-export-002: trace span with valid task-t attributes")
    @Tag("priority:P0") @Tag("execution:smoke")
    void traceSpanWithValidTaskTAttributes() {
        try (var span = obs.trace("SendMessage", SignalKind.CLIENT,
                Map.of("gen_ai.agent.a2a.operation.name", "SendMessage",
                        "gen_ai.agent.a2at.extension.name", "task-t",
                        "gen_ai.agent.a2at.task.type", "fault-diagnosis"))) {
            span.ok();
        }
        sdk.flush(2, java.util.concurrent.TimeUnit.SECONDS);
        var spans = spanExporter.getFinishedSpanItems();
        assertFalse(spans.isEmpty(), "At least 1 span should be exported");
        assertEquals("SendMessage", spans.get(0).getName());
    }

    @Test
    @DisplayName("FIT-observability-sdk-java-signal-export-003: metric with valid task-t dimensions")
    @Tag("priority:P0") @Tag("execution:smoke")
    void metricWithValidTaskTDimensions() {
        obs.metric("task.count", 1, Map.of(
                "gen_ai.agent.a2at.task.type", "fault-diagnosis"));
        sdk.flush(2, java.util.concurrent.TimeUnit.SECONDS);
        var metrics = metricReader.getMetrics();
        assertFalse(metrics.isEmpty(), "At least 1 metric should be exported");
    }

    @Test
    @DisplayName("FIT-observability-sdk-java-signal-export-004: log record with valid message attributes")
    @Tag("priority:P0") @Tag("execution:smoke")
    void logRecordWithValidMessageAttributes() {
        obs.log("message", LogSeverity.INFO, "test body", Map.of(
                "gen_ai.agent.a2at.extension.name", "task-t",
                "gen_ai.agent.a2at.task.type", "fault-diagnosis"));
        sdk.flush(2, java.util.concurrent.TimeUnit.SECONDS);
        var logs = logExporter.getFinishedLogRecordItems();
        assertFalse(logs.isEmpty(), "At least 1 log should be exported");
    }

    @Test
    @DisplayName("FIT-observability-sdk-java-signal-export-005: span error records exception")
    @Tag("priority:P1") @Tag("execution:full")
    void spanErrorRecordsException() {
        try (var span = obs.trace("SendMessage", SignalKind.SERVER,
                Map.of("gen_ai.agent.a2a.operation.name", "SendMessage",
                        "gen_ai.agent.a2at.extension.name", "task-t",
                        "gen_ai.agent.a2at.task.type", "fault-diagnosis"))) {
            span.error(new RuntimeException("test failure"));
        }
        sdk.flush(2, java.util.concurrent.TimeUnit.SECONDS);
        var spans = spanExporter.getFinishedSpanItems();
        assertFalse(spans.isEmpty());
        assertEquals(io.opentelemetry.api.trace.StatusCode.ERROR,
                spans.get(0).getStatus().getStatusCode());
    }

    @Test
    @DisplayName("FIT-observability-sdk-java-signal-export-006: metric linked to span context")
    @Tag("priority:P1") @Tag("execution:full")
    void metricLinkedToSpanContext() {
        try (var span = obs.trace("SendMessage", SignalKind.SERVER,
                Map.of("gen_ai.agent.a2a.operation.name", "SendMessage",
                        "gen_ai.agent.a2at.extension.name", "task-t",
                        "gen_ai.agent.a2at.task.type", "fault-diagnosis"))) {
            obs.metric("task.duration", 150, Map.of(
                    "gen_ai.agent.a2at.task.type", "fault-diagnosis"), span);
            span.ok();
        }
        sdk.flush(2, java.util.concurrent.TimeUnit.SECONDS);
        assertFalse(spanExporter.getFinishedSpanItems().isEmpty());
        assertFalse(metricReader.getMetrics().isEmpty());
    }

    @Test
    @DisplayName("FIT-observability-sdk-java-signal-export-007: log attached to span context")
    @Tag("priority:P1") @Tag("execution:full")
    void logAttachedToSpanContext() {
        try (var span = obs.trace("SendMessage", SignalKind.SERVER,
                Map.of("gen_ai.agent.a2a.operation.name", "SendMessage",
                        "gen_ai.agent.a2at.extension.name", "task-t",
                        "gen_ai.agent.a2at.task.type", "fault-diagnosis"))) {
            obs.log("message", LogSeverity.INFO, "task received", Map.of(
                    "gen_ai.agent.a2at.extension.name", "task-t"), span);
            span.ok();
        }
        sdk.flush(2, java.util.concurrent.TimeUnit.SECONDS);
        assertFalse(logExporter.getFinishedLogRecordItems().isEmpty());
    }

    @Test
    @DisplayName("FIT-observability-sdk-java-signal-export-008: flush forces immediate export")
    @Tag("priority:P1") @Tag("execution:full")
    void flushForcesImmediateExport() {
        try (var span = obs.trace("SendMessage", SignalKind.CLIENT,
                Map.of("gen_ai.agent.a2a.operation.name", "SendMessage",
                        "gen_ai.agent.a2at.extension.name", "task-t",
                        "gen_ai.agent.a2at.task.type", "fault-diagnosis"))) {
            span.ok();
        }
        assertTrue(sdk.flush(5, java.util.concurrent.TimeUnit.SECONDS));
        assertFalse(spanExporter.getFinishedSpanItems().isEmpty());
    }
}
