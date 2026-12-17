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

@DisplayName("A2A-T Signal Coverage Tests")
@Tag("feature:observability-sdk-java") @Tag("environment:offline") @Tag("components:observability-sdk-java")
class A2ATSignalCoverageTest {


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
    @DisplayName("FIT-observability-sdk-java-a2at-coverage-001: SendMessage CLIENT span")
    @Tag("priority:P0") @Tag("execution:smoke")
    void sendMessageClientSpan() {
        try (var span = obs.trace("SendMessage", SignalKind.CLIENT,
                Map.of("gen_ai.agent.a2a.operation.name", "SendMessage",
                        "gen_ai.agent.a2at.extension.name", "task-t",
                        "gen_ai.agent.a2at.task.type", "fault-diagnosis"))) {
            span.ok();
        }
        flushInMemory();
        var spans = spanExporter.getFinishedSpanItems();
        assertFalse(spans.isEmpty());
        assertEquals("SendMessage", spans.get(0).getName());
    }

    @Test
    @DisplayName("FIT-observability-sdk-java-a2at-coverage-002: SendMessage SERVER span")
    @Tag("priority:P0") @Tag("execution:smoke")
    void sendMessageServerSpan() {
        try (var span = obs.trace("SendMessage", SignalKind.SERVER,
                Map.of("gen_ai.agent.a2a.operation.name", "SendMessage",
                        "gen_ai.agent.a2at.extension.name", "task-t",
                        "gen_ai.agent.a2at.task.type", "fault-diagnosis"))) {
            span.ok();
        }
        flushInMemory();
        var spans = spanExporter.getFinishedSpanItems();
        assertFalse(spans.isEmpty());
    }

    @Test
    @DisplayName("FIT-observability-sdk-java-a2at-coverage-003: SendStreamingMessage with event and end children")
    @Tag("priority:P1") @Tag("execution:full")
    void streamingMessageSpans() {
        try (var parent = obs.trace("SendStreamingMessage", SignalKind.SERVER,
                Map.of("gen_ai.agent.a2a.operation.name", "SendStreamingMessage",
                        "gen_ai.agent.a2at.extension.name", "task-t",
                        "gen_ai.agent.a2at.task.type", "fault-diagnosis"))) {
            try (var event = obs.trace("SendStreamingMessage-event", SignalKind.CLIENT,
                    Map.of("gen_ai.agent.a2a.streaming-event", "progress",
                            "gen_ai.agent.a2at.extension.name", "task-t"), parent)) {
                event.ok();
            }
            try (var end = obs.trace("SendStreamingMessage-end", SignalKind.CLIENT,
                    Map.of("gen_ai.agent.a2at.extension.name", "task-t"), parent)) {
                end.ok();
            }
            parent.ok();
        }
        flushInMemory();
        assertEquals(3, spanExporter.getFinishedSpanItems().size());
    }

    @Test
    @DisplayName("FIT-observability-sdk-java-a2at-coverage-004: task management operations")
    @Tag("priority:P1") @Tag("execution:full")
    void taskManagementOperations() {
        for (String op : new String[]{"GetTask", "ListTasks", "CancelTask", "SubscribeToTask"}) {
            try (var span = obs.trace(op, SignalKind.CLIENT,
                    Map.of("gen_ai.agent.a2a.operation.name", op))) {
                span.ok();
            }
        }
        flushInMemory();
        assertEquals(4, spanExporter.getFinishedSpanItems().size());
    }

    @Test
    @DisplayName("FIT-observability-sdk-java-a2at-coverage-005: Negotiation-T extension")
    @Tag("priority:P1") @Tag("execution:full")
    void negotiationExtension() {
        try (var span = obs.trace("SendMessage", SignalKind.CLIENT,
                Map.of("gen_ai.agent.a2a.operation.name", "SendMessage",
                        "gen_ai.agent.a2at.extension.name", "negotiation-t",
                        "gen_ai.agent.a2at.negotiation.id", "neg-001",
                        "gen_ai.agent.a2at.negotiation.round", 1,
                        "gen_ai.agent.a2at.negotiation.performative", "PROPOSE"))) {
            span.ok();
        }
        obs.metric("negotiation.count", 1, Map.of(
                "gen_ai.agent.a2at.negotiation.result", "accept"));
        flushInMemory();
        assertFalse(spanExporter.getFinishedSpanItems().isEmpty());
        assertFalse(metricReader.collectAllMetrics().isEmpty());
    }

    @Test
    @DisplayName("FIT-observability-sdk-java-a2at-coverage-006: Notification-T and Authorization-T")
    @Tag("priority:P1") @Tag("execution:full")
    void notificationAndAuthorizationExtensions() {
        try (var notif = obs.trace("SendMessage", SignalKind.CLIENT,
                Map.of("gen_ai.agent.a2a.operation.name", "SendMessage",
                        "gen_ai.agent.a2at.extension.name", "notification-t",
                        "gen_ai.agent.a2at.notification.topic", "fault-alert"))) {
            notif.ok();
        }
        try (var auth = obs.trace("SendMessage", SignalKind.CLIENT,
                Map.of("gen_ai.agent.a2a.operation.name", "SendMessage",
                        "gen_ai.agent.a2at.extension.name", "authorization-t",
                        "gen_ai.agent.a2at.authorization.policy.operation.type", "add"))) {
            auth.ok();
        }
        flushInMemory();
        assertEquals(2, spanExporter.getFinishedSpanItems().size());
    }

    private boolean flushInMemory() {
        return otel.getSdkTracerProvider().forceFlush().join(2, java.util.concurrent.TimeUnit.SECONDS).isSuccess()
                && otel.getSdkMeterProvider().forceFlush().join(2, java.util.concurrent.TimeUnit.SECONDS).isSuccess()
                && otel.getSdkLoggerProvider().forceFlush().join(2, java.util.concurrent.TimeUnit.SECONDS).isSuccess();
    }
}
