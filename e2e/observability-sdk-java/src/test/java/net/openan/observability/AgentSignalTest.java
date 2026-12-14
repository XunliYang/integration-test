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

@DisplayName("Agent Signal Tests")
@@Tag("feature:observability-sdk-java") @Tag("environment:offline") @Tag("components:observability-sdk-java")
class AgentSignalTest {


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
    @DisplayName("FIT-observability-sdk-java-agent-001: substep span with agent name")
    @Tag("priority:P0") @Tag("execution:smoke")
    void substepSpan() {
        try (var span = obs.trace("substep.analyze", SignalKind.INTERNAL,
                Map.of("gen_ai.agent.name", "fault-diagnosis-agent",
                        "gen_ai.agent.a2at.substep.name", "analyze",
                        "gen_ai.agent.a2at.substep.status", "success"))) {
            span.ok();
        }
        sdk.flush(2, java.util.concurrent.TimeUnit.SECONDS);
        var spans = spanExporter.getFinishedSpanItems();
        assertFalse(spans.isEmpty());
        assertEquals("substep.analyze", spans.get(0).getName());
    }

    @Test
    @DisplayName("FIT-observability-sdk-java-agent-002: token usage metrics with required dimensions")
    @Tag("priority:P1") @Tag("execution:full")
    void tokenUsageMetrics() {
        var dims = Map.of(
                "gen_ai.operation.name", "inference",
                "gen_ai.provider.name", "deepseek",
                "gen_ai.token.modality", "text");
        obs.metric("gen_ai.client.inference.usage.input_tokens", 1500, dims);
        obs.metric("gen_ai.client.inference.usage.output_tokens", 800, dims);
        sdk.flush(2, java.util.concurrent.TimeUnit.SECONDS);
        assertFalse(metricReader.getMetrics().isEmpty());
    }

    @Test
    @DisplayName("FIT-observability-sdk-java-agent-003: agent lifecycle log and substep log")
    @Tag("priority:P1") @Tag("execution:full")
    void agentLifecycleAndSubstepLog() {
        try (var substep = obs.trace("substep.analyze", SignalKind.INTERNAL,
                Map.of("gen_ai.agent.name", "fault-diagnosis-agent",
                        "gen_ai.agent.a2at.substep.name", "analyze",
                        "gen_ai.agent.a2at.substep.status", "running"))) {
            obs.log("agent.lcm", LogSeverity.INFO, "agent started", Map.of(
                    "gen_ai.agent.name", "fault-diagnosis-agent",
                    "gen_ai.agent.a2at.agent.state", "active"), substep);
            substep.attributes(Map.of("gen_ai.agent.a2at.substep.status", "success"));
            obs.log("substep", LogSeverity.INFO, "completed", Map.of(
                    "gen_ai.agent.name", "fault-diagnosis-agent",
                    "gen_ai.agent.a2at.substep.name", "analyze",
                    "gen_ai.agent.a2at.substep.status", "success"), substep);
            substep.ok();
        }
        sdk.flush(2, java.util.concurrent.TimeUnit.SECONDS);
        assertFalse(logExporter.getFinishedLogRecordItems().isEmpty());
    }
}
