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

@DisplayName("Supplementary Coverage Tests")
@@Tag("feature:observability-sdk-java") @Tag("environment:offline") @Tag("components:observability-sdk-java")
class SupplementaryCoverageTest {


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
    @DisplayName("FIT-observability-sdk-java-metric-coverage-001: gen_ai.client.operation.duration")
    @Tag("priority:P1") @Tag("execution:full")
    void metric_coverage_001() {
        obs.metric("gen_ai.client.operation.duration", 0.15, Map.of("gen_ai.agent.a2a.operation.name", "SendMessage"));
        sdk.flush(2, java.util.concurrent.TimeUnit.SECONDS);
        assertFalse(metricReader.getMetrics().isEmpty(), "Metric gen_ai.client.operation.duration should be exported");
    }

    @Test
    @DisplayName("FIT-observability-sdk-java-metric-coverage-002: gen_ai.agent.a2a.streaming.duration")
    @Tag("priority:P1") @Tag("execution:full")
    void metric_coverage_002() {
        obs.metric("gen_ai.agent.a2a.streaming.duration", 2.5, Map.of("gen_ai.agent.a2a.operation.name", "SendStreamingMessage"));
        sdk.flush(2, java.util.concurrent.TimeUnit.SECONDS);
        assertFalse(metricReader.getMetrics().isEmpty(), "Metric gen_ai.agent.a2a.streaming.duration should be exported");
    }

    @Test
    @DisplayName("FIT-observability-sdk-java-metric-coverage-003: negotiation.rounds")
    @Tag("priority:P1") @Tag("execution:full")
    void metric_coverage_003() {
        obs.metric("negotiation.rounds", 3, Map.of("gen_ai.agent.a2at.negotiation.result", "accept"));
        sdk.flush(2, java.util.concurrent.TimeUnit.SECONDS);
        assertFalse(metricReader.getMetrics().isEmpty(), "Metric negotiation.rounds should be exported");
    }

    @Test
    @DisplayName("FIT-observability-sdk-java-metric-coverage-004: notification.count")
    @Tag("priority:P1") @Tag("execution:full")
    void metric_coverage_004() {
        obs.metric("notification.count", 1, Map.of("gen_ai.agent.a2at.notification.topic", "fault-alert"));
        sdk.flush(2, java.util.concurrent.TimeUnit.SECONDS);
        assertFalse(metricReader.getMetrics().isEmpty(), "Metric notification.count should be exported");
    }

    @Test
    @DisplayName("FIT-observability-sdk-java-metric-coverage-005: authorization.preauthorize.count")
    @Tag("priority:P1") @Tag("execution:full")
    void metric_coverage_005() {
        obs.metric("authorization.preauthorize.count", 1, Map.of("gen_ai.agent.a2at.authorization.policy.operation.type", "query"));
        sdk.flush(2, java.util.concurrent.TimeUnit.SECONDS);
        assertFalse(metricReader.getMetrics().isEmpty(), "Metric authorization.preauthorize.count should be exported");
    }

    @Test
    @DisplayName("FIT-observability-sdk-java-metric-coverage-006: authorization.preauthorize.duration")
    @Tag("priority:P1") @Tag("execution:full")
    void metric_coverage_006() {
        obs.metric("authorization.preauthorize.duration", 50, Map.of("gen_ai.agent.a2at.authorization.policy.operation.type", "query"));
        sdk.flush(2, java.util.concurrent.TimeUnit.SECONDS);
        assertFalse(metricReader.getMetrics().isEmpty(), "Metric authorization.preauthorize.duration should be exported");
    }

    @Test
    @DisplayName("FIT-observability-sdk-java-metric-coverage-007: authorization.execute.count")
    @Tag("priority:P1") @Tag("execution:full")
    void metric_coverage_007() {
        obs.metric("authorization.execute.count", 1, Map.of("gen_ai.agent.a2at.authorization.policy.operation.type", "execute"));
        sdk.flush(2, java.util.concurrent.TimeUnit.SECONDS);
        assertFalse(metricReader.getMetrics().isEmpty(), "Metric authorization.execute.count should be exported");
    }

    @Test
    @DisplayName("FIT-observability-sdk-java-metric-coverage-008: substep.duration")
    @Tag("priority:P1") @Tag("execution:full")
    void metric_coverage_008() {
        obs.metric("substep.duration", 200, Map.of("gen_ai.agent.a2at.substep.status", "success", "gen_ai.agent.name", "agent"));
        sdk.flush(2, java.util.concurrent.TimeUnit.SECONDS);
        assertFalse(metricReader.getMetrics().isEmpty(), "Metric substep.duration should be exported");
    }

    @Test
    @DisplayName("FIT-observability-sdk-java-metric-coverage-009: substep.count")
    @Tag("priority:P1") @Tag("execution:full")
    void metric_coverage_009() {
        obs.metric("substep.count", 1, Map.of("gen_ai.agent.a2at.substep.status", "success", "gen_ai.agent.name", "agent"));
        sdk.flush(2, java.util.concurrent.TimeUnit.SECONDS);
        assertFalse(metricReader.getMetrics().isEmpty(), "Metric substep.count should be exported");
    }

    @Test
    @DisplayName("FIT-observability-sdk-java-metric-coverage-010: step.duration")
    @Tag("priority:P1") @Tag("execution:full")
    void metric_coverage_010() {
        obs.metric("step.duration", 1000, Map.of("gen_ai.agent.a2at.workflow.step.status", "success", "gen_ai.agent.name", "agent"));
        sdk.flush(2, java.util.concurrent.TimeUnit.SECONDS);
        assertFalse(metricReader.getMetrics().isEmpty(), "Metric step.duration should be exported");
    }

    @Test
    @DisplayName("FIT-observability-sdk-java-metric-coverage-011: step.count")
    @Tag("priority:P1") @Tag("execution:full")
    void metric_coverage_011() {
        obs.metric("step.count", 1, Map.of("gen_ai.agent.a2at.workflow.step.status", "success", "gen_ai.agent.name", "agent"));
        sdk.flush(2, java.util.concurrent.TimeUnit.SECONDS);
        assertFalse(metricReader.getMetrics().isEmpty(), "Metric step.count should be exported");
    }

    @Test
    @DisplayName("FIT-observability-sdk-java-trace-coverage-001: SubscribeToTask-event and -end")
    @Tag("priority:P1") @Tag("execution:full")
    void subscribeToTaskEventAndEnd() {
        try (var parent = obs.trace("SubscribeToTask", SignalKind.CLIENT,
                Map.of("gen_ai.agent.a2a.operation.name", "SubscribeToTask",
                        "gen_ai.agent.a2at.extension.name", "task-t",
                        "gen_ai.agent.a2at.task.type", "fault-diagnosis"))) {
            try (var event = obs.trace("SubscribeToTask-event", SignalKind.CLIENT,
                    Map.of("gen_ai.agent.a2a.operation.name", "SubscribeToTask",
                            "gen_ai.agent.a2at.extension.name", "task-t"), parent)) {
                event.ok();
            }
            try (var end = obs.trace("SubscribeToTask-end", SignalKind.CLIENT,
                    Map.of("gen_ai.agent.a2a.operation.name", "SubscribeToTask",
                            "gen_ai.agent.a2at.extension.name", "task-t"), parent)) {
                end.ok();
            }
            parent.ok();
        }
        sdk.flush(2, java.util.concurrent.TimeUnit.SECONDS);
        assertEquals(3, spanExporter.getFinishedSpanItems().size());
    }

    @Test
    @DisplayName("FIT-observability-sdk-java-trace-coverage-002: push notification config CRUD")
    @Tag("priority:P1") @Tag("execution:full")
    void pushNotificationConfigCRUD() {
        for (String op : new String[]{"CreateTaskPushNotificationConfig", "GetTaskPushNotificationConfig", "ListTaskPushNotificationConfigs", "DeleteTaskPushNotificationConfig"}) {
            try (var span = obs.trace(op, SignalKind.CLIENT,
                    Map.of("gen_ai.agent.a2a.operation.name", op,
                            "gen_ai.agent.a2at.extension.name", "task-t",
                            "gen_ai.agent.a2at.task.type", "management"))) {
                span.ok();
            }
        }
        sdk.flush(2, java.util.concurrent.TimeUnit.SECONDS);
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
        sdk.flush(2, java.util.concurrent.TimeUnit.SECONDS);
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
        sdk.flush(2, java.util.concurrent.TimeUnit.SECONDS);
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
        sdk.flush(2, java.util.concurrent.TimeUnit.SECONDS);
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
        sdk.flush(2, java.util.concurrent.TimeUnit.SECONDS);
        assertFalse(spanExporter.getFinishedSpanItems().isEmpty());
    }
}
