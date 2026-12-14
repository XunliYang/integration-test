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

@DisplayName("Workflow Signal Tests")
@@Tag("feature:observability-sdk-java") @Tag("environment:offline") @Tag("components:observability-sdk-java")
class WorkflowSignalTest {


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
    @DisplayName("FIT-observability-sdk-java-workflow-001: workflow root span")
    @Tag("priority:P0") @Tag("execution:smoke")
    void workflowRootSpan() {
        try (var span = obs.trace("workflow", SignalKind.INTERNAL,
                Map.of("gen_ai.agent.a2at.workflow.id", "wf-001",
                        "gen_ai.agent.a2at.workflow.type", "fault-diagnosis",
                        "gen_ai.agent.a2at.workflow.status", "running"))) {
            span.attributes(Map.of("gen_ai.agent.a2at.workflow.status", "success"));
            span.ok();
        }
        sdk.flush(2, java.util.concurrent.TimeUnit.SECONDS);
        var spans = spanExporter.getFinishedSpanItems();
        assertFalse(spans.isEmpty());
        assertEquals("workflow", spans.get(0).getName());
    }

    @Test
    @DisplayName("FIT-observability-sdk-java-workflow-002: step span as child of workflow")
    @Tag("priority:P1") @Tag("execution:full")
    void stepSpanChildOfWorkflow() {
        try (var wf = obs.trace("workflow", SignalKind.INTERNAL,
                Map.of("gen_ai.agent.a2at.workflow.id", "wf-002",
                        "gen_ai.agent.a2at.workflow.type", "fault-diagnosis",
                        "gen_ai.agent.a2at.workflow.status", "running"))) {
            try (var step = obs.trace("step.intake", SignalKind.INTERNAL,
                    Map.of("gen_ai.agent.a2at.workflow.step.name", "intake",
                            "gen_ai.agent.a2at.workflow.step.id", "step-0",
                            "gen_ai.agent.a2at.workflow.step.status", "success"), wf)) {
                step.ok();
            }
            wf.ok();
        }
        sdk.flush(2, java.util.concurrent.TimeUnit.SECONDS);
        assertEquals(2, spanExporter.getFinishedSpanItems().size());
    }

    @Test
    @DisplayName("FIT-observability-sdk-java-workflow-003: workflow and step metrics")
    @Tag("priority:P1") @Tag("execution:full")
    void workflowAndStepMetrics() {
        try (var wf = obs.trace("workflow", SignalKind.INTERNAL,
                Map.of("gen_ai.agent.a2at.workflow.id", "wf-003",
                        "gen_ai.agent.a2at.workflow.type", "complaint-handling",
                        "gen_ai.agent.a2at.workflow.status", "running"))) {
            obs.metric("workflow.duration", 5000, Map.of(
                    "gen_ai.agent.a2at.workflow.type", "complaint-handling",
                    "gen_ai.agent.a2at.workflow.status", "success"), wf);
            obs.metric("workflow.count", 1, Map.of(
                    "gen_ai.agent.a2at.workflow.type", "complaint-handling",
                    "gen_ai.agent.a2at.workflow.status", "success"), wf);
            wf.ok();
        }
        sdk.flush(2, java.util.concurrent.TimeUnit.SECONDS);
        assertFalse(metricReader.getMetrics().isEmpty());
    }

    @Test
    @DisplayName("FIT-observability-sdk-java-workflow-004: workflow and step logs")
    @Tag("priority:P1") @Tag("execution:full")
    void workflowAndStepLogs() {
        try (var wf = obs.trace("workflow", SignalKind.INTERNAL,
                Map.of("gen_ai.agent.a2at.workflow.id", "wf-004",
                        "gen_ai.agent.a2at.workflow.type", "fault-diagnosis",
                        "gen_ai.agent.a2at.workflow.status", "running"))) {
            obs.log("workflow", LogSeverity.INFO, "workflow started", Map.of(
                    "gen_ai.agent.a2at.workflow.id", "wf-004",
                    "gen_ai.agent.a2at.workflow.type", "fault-diagnosis",
                    "gen_ai.agent.a2at.workflow.status", "running"), wf);
            try (var step = obs.trace("step.diagnosis", SignalKind.INTERNAL,
                    Map.of("gen_ai.agent.a2at.workflow.step.name", "diagnosis",
                            "gen_ai.agent.a2at.workflow.step.id", "step-1",
                            "gen_ai.agent.a2at.workflow.step.status", "success"), wf)) {
                obs.log("step", LogSeverity.INFO, "step completed", Map.of(
                        "gen_ai.agent.a2at.workflow.step.name", "diagnosis",
                        "gen_ai.agent.a2at.workflow.step.id", "step-1",
                        "gen_ai.agent.a2at.workflow.step.status", "success"), step);
                step.ok();
            }
            wf.ok();
        }
        sdk.flush(2, java.util.concurrent.TimeUnit.SECONDS);
        assertFalse(logExporter.getFinishedLogRecordItems().isEmpty());
    }
}
