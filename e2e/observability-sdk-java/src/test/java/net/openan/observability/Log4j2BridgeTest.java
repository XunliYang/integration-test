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

@DisplayName("Log4j2 Bridge Tests")
@Tag("feature:observability-sdk-java") @Tag("environment:offline") @Tag("components:observability-sdk-java")
class Log4j2BridgeTest {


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
    @DisplayName("FIT-observability-sdk-java-log4j2-001: Log4j2 appender class is loadable")
    @Tag("priority:P2") @Tag("execution:full")
    void log4j2AppenderClassIsLoadable() {
        assertDoesNotThrow(() -> {
            var cls = Class.forName("net.openan.observability.log4j2.OpenanObservabilityLog4j2Appender");
            assertNotNull(cls);
        });
    }

    @Test
    @DisplayName("FIT-observability-sdk-java-log4j2-002: general logRecord API creates log")
    @Tag("priority:P2") @Tag("execution:full")
    void generalLogRecordApiCreatesLog() {
        obs.logRecord(LogSeverity.WARN, "application event", Map.of("key", "value"));
        obs.logRecord("error-event", LogSeverity.ERROR, "error event",
                Map.of("key", "value"),
                java.time.Instant.now(), new RuntimeException("test"), null);
        flushInMemory();
        var logs = logExporter.getFinishedLogRecordItems();
        assertFalse(logs.isEmpty(), "InMemoryLogRecordExporter should have log records");
    }

    @Test
    @DisplayName("FIT-observability-sdk-java-log4j2-003: Log4j2 create method via reflection")
    @Tag("priority:P2") @Tag("execution:full")
    void log4j2CreateMethodReflection() {
        assertDoesNotThrow(() -> {
            var cls = Class.forName("net.openan.observability.log4j2.OpenanObservabilityLog4j2Appender");
            var method = cls.getDeclaredMethod("create",
                    String.class, Observability.class, String.class, String.class);
            assertNotNull(method);
        });
    }

    private boolean flushInMemory() {
        return otel.getSdkTracerProvider().forceFlush().join(2, java.util.concurrent.TimeUnit.SECONDS).isSuccess()
                && otel.getSdkMeterProvider().forceFlush().join(2, java.util.concurrent.TimeUnit.SECONDS).isSuccess()
                && otel.getSdkLoggerProvider().forceFlush().join(2, java.util.concurrent.TimeUnit.SECONDS).isSuccess();
    }
}
