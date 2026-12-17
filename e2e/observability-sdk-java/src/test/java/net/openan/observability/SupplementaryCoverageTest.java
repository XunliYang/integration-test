package net.openan.observability;

import io.opentelemetry.sdk.testing.exporter.InMemorySpanExporter;
import io.opentelemetry.sdk.testing.exporter.InMemoryMetricExporter;
import io.opentelemetry.sdk.testing.exporter.InMemoryLogRecordExporter;
import io.opentelemetry.sdk.trace.export.SimpleSpanProcessor;
import io.opentelemetry.sdk.trace.SdkTracerProvider;
import io.opentelemetry.sdk.metrics.SdkMeterProvider;
import io.opentelemetry.sdk.testing.exporter.InMemoryMetricReader;
import io.opentelemetry.sdk.logs.SdkLoggerProvider;
import io.opentelemetry.sdk.logs.export.SimpleLogRecordProcessor;
import org.junit.jupiter.api.*;
import java.util.Map;
import static org.junit.jupiter.api.Assertions.*;

@DisplayName("Supplementary Coverage Tests")
@Tag("feature:observability-sdk-java") @Tag("environment:offline") @Tag("components:observability-sdk-java")
class SupplementaryCoverageTest {


    private io.opentelemetry.sdk.OpenTelemetrySdk otel;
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

        otel = io.opentelemetry.sdk.OpenTelemetrySdk.builder()
                .setTracerProvider(tp)
                .setMeterProvider(mp)
                .setLoggerProvider(lp)
                .build();

        obs = new Observability(otel);
    }

    @AfterEach
    void tearDown() {
        if (otel != null) {
            otel.close();
        }
    }


    @Test
    @DisplayName("FIT-observability-sdk-java-metric-coverage-001: gen_ai.client.operation.duration")
    @Tag("priority:P1") @Tag("execution:full")
    void metric_coverage_001() {
        obs.metric("gen_ai.client.operation.duration", 0.15, Map.of("gen_ai.agent.a2a.operation.name", "SendMessage"));
        flushInMemory();
        assertFalse(metricReader.collectAllMetrics().isEmpty(), "Metric gen_ai.client.operation.duration should be exported");
    }

    @Test
    @DisplayName("FIT-observability-sdk-java-metric-coverage-002: gen_ai.agent.a2a.streaming.duration")
    @Tag("priority:P1") @Tag("execution:full")
    void metric_coverage_002() {
        obs.metric("gen_ai.agent.a2a.streaming.duration", 2.5, Map.of("gen_ai.agent.a2a.operation.name", "SendStreamingMessage"));
        flushInMemory();
        assertFalse(metricReader.collectAllMetrics().isEmpty(), "Metric gen_ai.agent.a2a.streaming.duration should be exported");
    }

    @Test
    @DisplayName("FIT-observability-sdk-java-metric-coverage-003: negotiation.rounds")
    @Tag("priority:P1") @Tag("execution:full")
    void metric_coverage_003() {
        obs.metric("negotiation.rounds", 3, Map.of("gen_ai.agent.a2at.negotiation.result", "accept"));
        flushInMemory();
        assertFalse(metricReader.collectAllMetrics().isEmpty(), "Metric negotiation.rounds should be exported");
    }

    @Test
    @DisplayName("FIT-observability-sdk-java-metric-coverage-004: notification.count")
    @Tag("priority:P1") @Tag("execution:full")
    void metric_coverage_004() {
        obs.metric("notification.count", 1, Map.of("gen_ai.agent.a2at.notification.topic", "fault-alert"));
        flushInMemory();
        assertFalse(metricReader.collectAllMetrics().isEmpty(), "Metric notification.count should be exported");
    }

    @Test
    @DisplayName("FIT-observability-sdk-java-metric-coverage-005: authorization.count (preauthorize)")
    @Tag("priority:P1") @Tag("execution:full")
    void metric_coverage_005() {
        obs.metric("authorization.count", 1, Map.of(
                "gen_ai.agent.a2at.authorization.stage", "preauthorize",
                "gen_ai.agent.a2at.authorization.policy.operation.type", "add"));
        flushInMemory();
        assertFalse(metricReader.collectAllMetrics().isEmpty(), "Metric authorization.count should be exported");
    }

    @Test
    @DisplayName("FIT-observability-sdk-java-metric-coverage-006: authorization.duration (preauthorize)")
    @Tag("priority:P1") @Tag("execution:full")
    void metric_coverage_006() {
        obs.metric("authorization.duration", 0.05, Map.of(
                "gen_ai.agent.a2at.authorization.stage", "preauthorize",
                "gen_ai.agent.a2at.authorization.policy.operation.type", "add"));
        flushInMemory();
        assertFalse(metricReader.collectAllMetrics().isEmpty(), "Metric authorization.duration should be exported");
    }

    @Test
    @DisplayName("FIT-observability-sdk-java-metric-coverage-007: authorization.count (execute)")
    @Tag("priority:P1") @Tag("execution:full")
    void metric_coverage_007() {
        obs.metric("authorization.count", 1, Map.of(
                "gen_ai.agent.a2at.authorization.stage", "execute",
                "gen_ai.agent.a2at.authorization.policy.operation.type", "modify"));
        flushInMemory();
        assertFalse(metricReader.collectAllMetrics().isEmpty(), "Metric authorization.count (execute) should be exported");
    }

    @Test
    @DisplayName("FIT-observability-sdk-java-metric-coverage-008: substep.duration")
    @Tag("priority:P1") @Tag("execution:full")
    void metric_coverage_008() {
        obs.metric("substep.duration", 200, Map.of("gen_ai.agent.a2at.substep.status", "success", "gen_ai.agent.name", "agent"));
        flushInMemory();
        assertFalse(metricReader.collectAllMetrics().isEmpty(), "Metric substep.duration should be exported");
    }

    @Test
    @DisplayName("FIT-observability-sdk-java-metric-coverage-009: substep.count")
    @Tag("priority:P1") @Tag("execution:full")
    void metric_coverage_009() {
        obs.metric("substep.count", 1, Map.of("gen_ai.agent.a2at.substep.status", "success", "gen_ai.agent.name", "agent"));
        flushInMemory();
        assertFalse(metricReader.collectAllMetrics().isEmpty(), "Metric substep.count should be exported");
    }

    @Test
    @DisplayName("FIT-observability-sdk-java-metric-coverage-010: step.duration")
    @Tag("priority:P1") @Tag("execution:full")
    void metric_coverage_010() {
        obs.metric("step.duration", 1000, Map.of("gen_ai.agent.a2at.workflow.step.status", "success", "gen_ai.agent.name", "agent"));
        flushInMemory();
        assertFalse(metricReader.collectAllMetrics().isEmpty(), "Metric step.duration should be exported");
    }

    @Test
    @DisplayName("FIT-observability-sdk-java-metric-coverage-011: step.count")
    @Tag("priority:P1") @Tag("execution:full")
    void metric_coverage_011() {
        obs.metric("step.count", 1, Map.of("gen_ai.agent.a2at.workflow.step.status", "success", "gen_ai.agent.name", "agent"));
        flushInMemory();
        assertFalse(metricReader.collectAllMetrics().isEmpty(), "Metric step.count should be exported");
    }

    @Test
    @DisplayName("FIT-observability-sdk-java-trace-coverage-001: SubscribeToTask-event and -end")
    @Tag("priority:P1") @Tag("execution:full")
    void subscribeToTaskEventAndEnd() {
        try (var parent = obs.trace("SubscribeToTask", SignalKind.CLIENT,
                Map.of("gen_ai.agent.a2a.operation.name", "SubscribeToTask"))) {
            try (var event = obs.trace("SubscribeToTask-event", SignalKind.CLIENT,
                    Map.of("gen_ai.agent.a2a.operation.name", "SubscribeToTask"), parent)) {
                event.ok();
            }
            try (var end = obs.trace("SubscribeToTask-end", SignalKind.CLIENT,
                    Map.of("gen_ai.agent.a2a.operation.name", "SubscribeToTask"), parent)) {
                end.ok();
            }
            parent.ok();
        }
        flushInMemory();
        assertEquals(3, spanExporter.getFinishedSpanItems().size());
    }

    @Test
    @DisplayName("FIT-observability-sdk-java-trace-coverage-002: push notification config CRUD")
    @Tag("priority:P1") @Tag("execution:full")
    void pushNotificationConfigCRUD() {
        for (String op : new String[]{"CreateTaskPushNotificationConfig", "GetTaskPushNotificationConfig", "ListTaskPushNotificationConfigs", "DeleteTaskPushNotificationConfig"}) {
            try (var span = obs.trace(op, SignalKind.CLIENT,
                    Map.of("gen_ai.agent.a2a.operation.name", op))) {
                span.ok();
            }
        }
        flushInMemory();
        assertEquals(4, spanExporter.getFinishedSpanItems().size());
    }

    @Test
    @DisplayName("FIT-observability-sdk-java-trace-coverage-003: GetExtendedAgentCard")
    @Tag("priority:P1") @Tag("execution:full")
    void getExtendedAgentCard() {
        try (var span = obs.trace("GetExtendedAgentCard", SignalKind.CLIENT,
                Map.of("gen_ai.agent.a2a.operation.name", "GetExtendedAgentCard"))) {
            span.ok();
        }
        flushInMemory();
        assertEquals(1, spanExporter.getFinishedSpanItems().size());
    }

    @Test
    @DisplayName("FIT-observability-sdk-java-api-coverage-001: log with Context parameter")
    @Tag("priority:P1") @Tag("execution:full")
    void logWithContext() {
        try (var span = obs.trace("SendMessage", SignalKind.SERVER,
                Map.of("gen_ai.agent.a2a.operation.name", "SendMessage",
                        "gen_ai.agent.a2at.extension.name", "task-t",
                        "gen_ai.agent.a2at.task.type", "fault-diagnosis"))) {
            try (var scope = span.makeCurrent()) {
                obs.log("message", LogSeverity.INFO, "log via context", Map.of(
                        "gen_ai.agent.a2at.extension.name", "task-t",
                        "gen_ai.agent.a2at.task.type", "fault-diagnosis"),
                        io.opentelemetry.context.Context.current());
            }
            span.ok();
        }
        flushInMemory();
        assertFalse(logExporter.getFinishedLogRecordItems().isEmpty());
    }

    @Test
    @DisplayName("FIT-observability-sdk-java-api-coverage-002: ObservationSpan.error() no-arg")
    @Tag("priority:P1") @Tag("execution:full")
    void spanErrorNoArg() {
        try (var span = obs.trace("SendMessage", SignalKind.SERVER,
                Map.of("gen_ai.agent.a2a.operation.name", "SendMessage",
                        "gen_ai.agent.a2at.extension.name", "task-t",
                        "gen_ai.agent.a2at.task.type", "fault-diagnosis"))) {
            span.error();
        }
        flushInMemory();
        var spans = spanExporter.getFinishedSpanItems();
        assertFalse(spans.isEmpty());
        assertEquals(io.opentelemetry.api.trace.StatusCode.ERROR,
                spans.get(0).getStatus().getStatusCode());
    }

    @Test
    @DisplayName("FIT-observability-sdk-java-api-coverage-003: ObservationSpan.end()")
    @Tag("priority:P1") @Tag("execution:full")
    void spanEnd() {
        var span = obs.trace("SendMessage", SignalKind.CLIENT,
                Map.of("gen_ai.agent.a2a.operation.name", "SendMessage",
                        "gen_ai.agent.a2at.extension.name", "task-t",
                        "gen_ai.agent.a2at.task.type", "fault-diagnosis"));
        span.ok();
        span.end();
        flushInMemory();
        assertFalse(spanExporter.getFinishedSpanItems().isEmpty());
    }

    private boolean flushInMemory() {
        return otel.getSdkTracerProvider().forceFlush().join(2, java.util.concurrent.TimeUnit.SECONDS).isSuccess()
                && otel.getSdkMeterProvider().forceFlush().join(2, java.util.concurrent.TimeUnit.SECONDS).isSuccess()
                && otel.getSdkLoggerProvider().forceFlush().join(2, java.util.concurrent.TimeUnit.SECONDS).isSuccess();
    }
}
