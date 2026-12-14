package net.openan.observability;

import org.junit.jupiter.api.*;
import java.time.Duration;
import java.util.Map;
import static org.junit.jupiter.api.Assertions.*;

@DisplayName("OTLP Export Config Tests")
@Tag("feature:observability-sdk-java") @Tag("environment:offline") @Tag("components:observability-sdk-java")
class OtlpExportConfigTest {

    @Test
    @DisplayName("FIT-observability-sdk-java-otlp-config-001: gRPC protocol")
    @Tag("priority:P0") @Tag("execution:smoke")
    void grpcProtocolConfig() {
        var config = SdkConfig.builder()
                .endpoint("http://127.0.0.1:4317").protocol("grpc")
                .serviceName("test-grpc").enabled(true).build();
        try (var sdk = ObservabilitySdk.start(config)) {
            assertTrue(sdk.isEnabled());
            sdk.flush(1, java.util.concurrent.TimeUnit.SECONDS);
        }
    }

    @Test
    @DisplayName("FIT-observability-sdk-java-otlp-config-002: HTTP/Protobuf protocol")
    @Tag("priority:P1") @Tag("execution:full")
    void httpProtocolConfig() {
        var config = SdkConfig.builder()
                .endpoint("http://127.0.0.1:4318").protocol("http/protobuf")
                .serviceName("test-http").enabled(true).build();
        try (var sdk = ObservabilitySdk.start(config)) {
            assertTrue(sdk.isEnabled());
            sdk.flush(1, java.util.concurrent.TimeUnit.SECONDS);
        }
    }

    @Test
    @DisplayName("FIT-observability-sdk-java-otlp-config-003: custom headers")
    @Tag("priority:P1") @Tag("execution:full")
    void customHeaders() {
        var config = SdkConfig.builder()
                .endpoint("http://127.0.0.1:4318").protocol("http/protobuf")
                .header("X-Custom", "value").header("Authorization", "Bearer token")
                .serviceName("test-headers").enabled(true).build();
        try (var sdk = ObservabilitySdk.start(config)) {
            assertTrue(sdk.isEnabled());
            sdk.flush(1, java.util.concurrent.TimeUnit.SECONDS);
        }
    }

    @Test
    @DisplayName("FIT-observability-sdk-java-otlp-config-004: export timeout")
    @Tag("priority:P2") @Tag("execution:full")
    void exportTimeout() {
        var config = SdkConfig.builder()
                .endpoint("http://127.0.0.1:4317").protocol("grpc")
                .exportTimeout(Duration.ofSeconds(5))
                .serviceName("test-timeout").enabled(true).build();
        try (var sdk = ObservabilitySdk.start(config)) {
            assertTrue(sdk.isEnabled());
            sdk.flush(1, java.util.concurrent.TimeUnit.SECONDS);
        }
    }

    @Test
    @DisplayName("FIT-observability-sdk-java-otlp-config-005: flush on unreachable endpoint")
    @Tag("priority:P1") @Tag("execution:full")
    void flushOnUnreachableEndpoint() {
        var config = SdkConfig.builder()
                .endpoint("http://127.0.0.1:59999").protocol("http/protobuf")
                .serviceName("test-unreachable").enabled(true).build();
        try (var sdk = ObservabilitySdk.start(config)) {
            var obs = sdk.observe();
            try (var span = obs.trace("SendMessage", SignalKind.CLIENT,
                    Map.of("gen_ai.agent.a2a.operation.name", "SendMessage",
                            "gen_ai.agent.a2at.extension.name", "task-t",
                            "gen_ai.agent.a2at.task.type", "fault-diagnosis"))) {
                span.ok();
            }
            boolean flushed = sdk.flush(2, java.util.concurrent.TimeUnit.SECONDS);
            assertFalse(flushed, "flush should return false on unreachable endpoint");
        }
    }
}
