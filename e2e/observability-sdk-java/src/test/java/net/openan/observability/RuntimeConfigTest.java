package net.openan.observability;

import org.junit.jupiter.api.*;
import static org.junit.jupiter.api.Assertions.*;

@DisplayName("Runtime Config Tests")
@Tag("feature:observability-sdk-java") @Tag("environment:offline") @Tag("components:observability-sdk-java")
class RuntimeConfigTest {

    @Test
    @DisplayName("FIT-observability-sdk-java-runtime-config-001: setEnabled(false) disables signals")
    @Tag("priority:P0") @Tag("execution:smoke")
    void setEnabledFalseDisablesSignals() {
        var config = SdkConfig.builder()
                .endpoint("http://127.0.0.1:4317").protocol("grpc")
                .serviceName("test-disable").enabled(true).build();
        try (var sdk = ObservabilitySdk.start(config)) {
            assertTrue(sdk.isEnabled());
            sdk.setEnabled(false);
            assertFalse(sdk.isEnabled());
            sdk.setEnabled(true);
            assertTrue(sdk.isEnabled());
        }
    }

    @Test
    @DisplayName("FIT-observability-sdk-java-runtime-config-002: updateExporters hot-swap")
    @Tag("priority:P1") @Tag("execution:full")
    void updateExportersHotSwap() {
        var config1 = SdkConfig.builder()
                .endpoint("http://127.0.0.1:4317").protocol("grpc")
                .serviceName("test-hotswap-1").enabled(true).build();
        var config2 = SdkConfig.builder()
                .endpoint("http://127.0.0.1:4318").protocol("http/protobuf")
                .serviceName("test-hotswap-2").enabled(true).build();
        try (var sdk = ObservabilitySdk.start(config1)) {
            var result = sdk.updateExporters(config2);
            assertNotNull(result);
            result.join(2, java.util.concurrent.TimeUnit.SECONDS);
            sdk.flush(1, java.util.concurrent.TimeUnit.SECONDS);
        }
    }
}
