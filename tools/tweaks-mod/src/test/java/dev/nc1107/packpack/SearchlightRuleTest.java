package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import org.junit.jupiter.api.Test;

class SearchlightRuleTest {
    @Test
    void aLampRefreshesOnceEveryRefreshTicksWhateverItsPlace() {
        for (long salt : new long[] {0, 1, -7, Long.MAX_VALUE}) {
            int refreshes = 0;
            for (long tick = 0; tick < 100; tick++) {
                refreshes += SearchlightRule.due(tick, salt) ? 1 : 0;
            }
            assertEquals(100 / SearchlightRule.REFRESH_TICKS, refreshes, "salt " + salt);
        }
    }

    @Test
    void aHundredthOfABlockIsNotWorthMovingTheBeam() {
        assertFalse(SearchlightRule.moved(0.05, 0.05, 0.05));
        assertTrue(SearchlightRule.moved(0.2, 0, 0));
        assertTrue(SearchlightRule.moved(0, -3, 0));
    }

    @Test
    void aBeamOutlivesALampThatTickedWithinTheStaleWindowAndNoLonger() {
        assertTrue(SearchlightRule.looksAfter(100, 100));
        assertTrue(SearchlightRule.looksAfter(100, 100 + SearchlightRule.STALE_TICKS));
        assertFalse(SearchlightRule.looksAfter(100, 101 + SearchlightRule.STALE_TICKS));
        assertFalse(SearchlightRule.looksAfter(Long.MIN_VALUE / 2, 0));
    }

    @Test
    void theBeamIsCheckedMoreOftenThanItGoesStale() {
        assertTrue(SearchlightRule.CHECK_TICKS < SearchlightRule.STALE_TICKS);
        assertTrue(SearchlightRule.REFRESH_TICKS < SearchlightRule.STALE_TICKS);
    }
}
