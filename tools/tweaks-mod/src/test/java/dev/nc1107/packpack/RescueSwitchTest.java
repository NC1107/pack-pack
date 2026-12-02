package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import org.junit.jupiter.api.Test;

class RescueSwitchTest {
    @Test
    void theRescueIsOffUnlessTheServerJvmIsStartedWithItsProperty() {
        assertEquals("packpack.agentRescue", RescueSwitch.PROPERTY);
        assertFalse(Boolean.getBoolean(RescueSwitch.PROPERTY), "nothing in the build or the test run sets it");
        assertFalse(RescueSwitch.enabled());
    }

    @Test
    void thePropertyTurnsItOnAndNothingElseDoes() {
        System.setProperty(RescueSwitch.PROPERTY, "true");
        try {
            assertTrue(RescueSwitch.enabled());
        } finally {
            System.clearProperty(RescueSwitch.PROPERTY);
        }
        assertFalse(RescueSwitch.enabled());
    }

    @Test
    void onlyPlayersCarryingTheAgentTagAreWatched() {
        assertEquals("packpack_agent", RescueSwitch.TAG);
    }
}
