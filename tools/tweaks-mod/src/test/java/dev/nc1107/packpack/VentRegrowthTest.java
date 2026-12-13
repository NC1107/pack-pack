package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertEquals;

import org.junit.jupiter.api.Test;

/**
 * The README, the quest book and the core's tooltip all say how fast a vent core grows ore back, and tests/test_vent_regrowth.py
 * holds that text to these numbers. Changing one is a design decision, so it takes a change here too.
 */
class VentRegrowthTest {
    private static final int TICKS_PER_MINUTE = 1200;
    private static final int TICKS_PER_DAY = 24000;

    @Test
    void aCoreGrowsOneOreBackEveryQuarterOfADay() {
        assertEquals(6000, VentFields.GROW_TICKS);
        assertEquals(TICKS_PER_DAY / 4, VentFields.GROW_TICKS);
        assertEquals(5, VentFields.GROW_TICKS / TICKS_PER_MINUTE);
    }

    @Test
    void aCoreMakesUpForAnAbsenceBySixteenOresAtMost() {
        assertEquals(16, VentFields.MAX_CATCH_UP);
    }
}
