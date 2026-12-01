package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

import org.junit.jupiter.api.Test;

class HelmConstantsTest {

    @Test
    void theGovernorNumbersTheTelemetryNeedsAreThere() {
        assertTrue(HelmConstants.number("governor", "lookahead_s") > 0);
        assertTrue(HelmConstants.number("governor", "lookahead_min") <= HelmConstants.number("governor", "lookahead_max"));
        assertTrue(HelmConstants.number("governor", "step") > 0);
        assertEquals(5, HelmConstants.integer("governor", "columns"));
    }
}
