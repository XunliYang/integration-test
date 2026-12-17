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

@DisplayName("Trace Context Propagation Tests")
@Tag("feature:observability-sdk-java") @Tag("environment:offline") @Tag("components:observability-sdk-java")
class TraceContextPropagationTest {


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
    @DisplayName("FIT-observability-sdk-java-propagation-001: inject traceparent into carrier")
    @Tag("priority:P1") @Tag("execution:full")
    void injectTraceparentIntoCarrier() {
        var carrier = new java.util.HashMap<String, String>();
        try (var span = obs.trace("SendMessage", SignalKind.CLIENT,
                Map.of("gen_ai.agent.a2a.operation.name", "SendMessage",
                        "gen_ai.agent.a2at.extension.name", "task-t",
                        "gen_ai.agent.a2at.task.type", "fault-diagnosis"))) {
            try (var scope = span.makeCurrent()) {
                TraceContextPropagation.inject(carrier, (c, k, v) -> c.put(k, v));
            }
            span.ok();
        }
        assertTrue(carrier.containsKey("traceparent"), "Carrier should contain traceparent");
    }

    @Test
    @DisplayName("FIT-observability-sdk-java-propagation-002: extract traceparent and create child span")
    @Tag("priority:P1") @Tag("execution:full")
    void extractTraceparentAndCreateChildSpan() {
        var carrier = new java.util.HashMap<String, String>();
        try (var span = obs.trace("SendMessage", SignalKind.CLIENT,
                Map.of("gen_ai.agent.a2a.operation.name", "SendMessage",
                        "gen_ai.agent.a2at.extension.name", "task-t",
                        "gen_ai.agent.a2at.task.type", "fault-diagnosis"))) {
            try (var scope = span.makeCurrent()) {
                TraceContextPropagation.inject(carrier, (c, k, v) -> c.put(k, v));
            }
            span.ok();
        }
        try (var scope = TraceContextPropagation.extractToCurrent(carrier,
                new TraceContextPropagation.Getter<java.util.Map<String, String>>() {
                    @Override public Iterable<String> keys(java.util.Map<String, String> c) { return c.keySet(); }
                    @Override public String get(java.util.Map<String, String> c, String key) { return c.get(key); }
                })) {
            try (var child = obs.trace("SendMessage", SignalKind.SERVER,
                    Map.of("gen_ai.agent.a2a.operation.name", "SendMessage",
                            "gen_ai.agent.a2at.extension.name", "task-t",
                            "gen_ai.agent.a2at.task.type", "fault-diagnosis"))) {
                child.ok();
            }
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
