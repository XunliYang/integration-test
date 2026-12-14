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

@DisplayName("Signal Validation Tests")
@@Tag("feature:observability-sdk-java") @Tag("environment:offline") @Tag("components:observability-sdk-java")
class SignalValidationTest {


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
    @DisplayName("FIT-observability-sdk-java-validation-001: unknown signal name produces no span")
    @Tag("priority:P1") @Tag("execution:full")
    void unknownSignalNameProducesNoSpan() {
        try (var span = obs.trace("UnknownOperation", SignalKind.CLIENT,
                Map.of("gen_ai.agent.a2at.extension.name", "task-t",
                        "gen_ai.agent.a2at.task.type", "fault-diagnosis"))) {
            span.ok();
        }
        sdk.flush(2, java.util.concurrent.TimeUnit.SECONDS);
        var spans = spanExporter.getFinishedSpanItems();
        boolean hasUnknown = spans.stream().anyMatch(s -> "UnknownOperation".equals(s.getName()));
        assertFalse(hasUnknown, "Unknown signal should not produce a span");
    }

    @Test
    @DisplayName("FIT-observability-sdk-java-validation-002: credential values in URL attributes are redacted")
    @Tag("priority:P1") @Tag("execution:full")
    void credentialValuesInUrlAttributesAreRedacted() {
        try (var span = obs.trace("SendPushNotification", SignalKind.CLIENT,
                Map.of("gen_ai.agent.a2a.operation.name", "SendPushNotification",
                        "gen_ai.agent.a2at.extension.name", "notification-t",
                        "gen_ai.agent.a2at.notification.topic", "fault-alert",
                        "gen_ai.agent.a2at.push.notification.url",
                        "https://user:secret@host.example.com/path"))) {
            span.ok();
        }
        sdk.flush(2, java.util.concurrent.TimeUnit.SECONDS);
        var spans = spanExporter.getFinishedSpanItems();
        assertFalse(spans.isEmpty());
        var urlAttr = spans.get(0).getAttributes().asMap().entrySet().stream()
                .filter(e -> e.getKey().getKey().contains("push.notification.url"))
                .findFirst();
        if (urlAttr.isPresent()) {
            String urlVal = String.valueOf(urlAttr.get().getValue());
            assertFalse(urlVal.contains("user:secret"), "URL credentials should be redacted");
        }
    }

    @Test
    @DisplayName("FIT-observability-sdk-java-validation-003: Task-T without task.type produces no span")
    @Tag("priority:P1") @Tag("execution:full")
    void taskTWithoutTaskTypeProducesNoSpan() {
        try (var span = obs.trace("SendMessage", SignalKind.CLIENT,
                Map.of("gen_ai.agent.a2a.operation.name", "SendMessage",
                        "gen_ai.agent.a2at.extension.name", "task-t"))) {
            span.ok();
        }
        sdk.flush(2, java.util.concurrent.TimeUnit.SECONDS);
        var spans = spanExporter.getFinishedSpanItems();
        boolean hasTaskT = spans.stream().anyMatch(s ->
                s.getAttributes().asMap().entrySet().stream()
                        .anyMatch(e -> "task-t".equals(String.valueOf(e.getValue()))));
        assertFalse(hasTaskT, "Span without required task.type should be rejected");
    }
}
