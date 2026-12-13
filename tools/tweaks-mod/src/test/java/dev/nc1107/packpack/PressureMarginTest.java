package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import org.junit.jupiter.api.Test;

class PressureMarginTest {
    @Test
    void aMarginHoldsPressureOffUntilItIsSpent() {
        assertTrue(PressureMargin.holdsOff(PressureMargin.GRANT_TICKS));
        assertTrue(PressureMargin.holdsOff(1));
        assertFalse(PressureMargin.holdsOff(0));
    }

    @Test
    void eachHitCostsFiveTicksAndTheMarginNeverGoesNegative() {
        assertEquals(PressureMargin.GRANT_TICKS - 5, PressureMargin.afterHit(PressureMargin.GRANT_TICKS));
        assertEquals(0, PressureMargin.afterHit(3));
        assertEquals(0, PressureMargin.afterHit(0));
    }

    @Test
    void theMarginLastsAMinuteOfHitsAtDeepSeasRate() {
        int left = PressureMargin.GRANT_TICKS;
        int hits = 0;
        while (PressureMargin.holdsOff(left)) {
            left = PressureMargin.afterHit(left);
            hits++;
        }
        assertEquals(60, hits / 4, "a hit every fifth tick is four a second");
    }
}
