package dev.nc1107.packpack;

import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

class JoinHoldTest {
    @Test
    void holdsUntilTheSeaIsDrawn() {
        assertTrue(JoinHold.keepsHolding(0, false, false));
        assertFalse(JoinHold.keepsHolding(0, false, true));
    }

    @Test
    void letsGoOfAPlayerWhoIsHitOrWaitedTooLong() {
        assertFalse(JoinHold.keepsHolding(0, true, false));
        assertFalse(JoinHold.keepsHolding(JoinHold.MAX_TICKS, false, false));
    }
}
