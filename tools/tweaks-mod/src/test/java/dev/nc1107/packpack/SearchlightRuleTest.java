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

    @Test
    void aLevelLensIsTippedDownAboutTenDegreesAndASteepOneIsNot() {
        double[] level = SearchlightRule.aim(0, 0, -1);
        assertEquals(0.0, level[0], 1e-9);
        assertEquals(10.0, Math.toDegrees(-Math.asin(level[1])), 0.5);
        assertEquals(1.0, Math.hypot(level[1], level[2]), 1e-9);
        double[] up = SearchlightRule.aim(0, 1, 0);
        assertEquals(1.0, up[1], 1e-9);
        double[] down = SearchlightRule.aim(0, -1, 0);
        assertEquals(-1.0, down[1], 1e-9);
    }

    @Test
    void aimIsAlwaysAUnitVector() {
        for (double[] v : new double[][] {{3, 0.2, -4}, {0, 0, 5}, {-1, -1, -1}, {0.1, 7, 0.1}}) {
            double[] a = SearchlightRule.aim(v[0], v[1], v[2]);
            assertEquals(1.0, Math.sqrt(a[0] * a[0] + a[1] * a[1] + a[2] * a[2]), 1e-9);
        }
    }

    @Test
    void openSeaIsLitToTheFullReachAndTheLastBeamIsAtItsEnd() {
        double length = SearchlightRule.litLength(SearchlightRule.CAST_LENGTH, false);
        assertEquals(SearchlightRule.CAST_LENGTH, length, 1e-9);
        assertEquals(SearchlightRule.CAST_LENGTH, SearchlightRule.stop(SearchlightRule.BEAM_COUNT - 1, length), 1e-9);
    }

    @Test
    void aSurfaceEndsTheLitLengthJustInFrontOfIt() {
        double length = SearchlightRule.litLength(12.0, true);
        assertEquals(12.0 - SearchlightRule.SURFACE_MARGIN, SearchlightRule.stop(SearchlightRule.BEAM_COUNT - 1, length), 1e-9);
        assertEquals(SearchlightRule.MIN_LENGTH, SearchlightRule.litLength(0.2, true), 1e-9);
    }

    @Test
    void theBeamsRunFromTheLensOutwardAndThereAreAsManyAsFractions() {
        assertEquals(SearchlightRule.BEAM_COUNT, SearchlightRule.FRACTIONS.length);
        double previous = 0.0;
        for (int i = 0; i < SearchlightRule.BEAM_COUNT; i++) {
            double stop = SearchlightRule.stop(i, SearchlightRule.CAST_LENGTH);
            assertTrue(stop > previous);
            previous = stop;
        }
    }

    @Test
    void neighbouringBeamsAreCloseEnoughToLeaveNoDarkGapOnAFullLine() {
        for (int i = 1; i < SearchlightRule.BEAM_COUNT; i++) {
            double gap = SearchlightRule.stop(i, SearchlightRule.CAST_LENGTH) - SearchlightRule.stop(i - 1, SearchlightRule.CAST_LENGTH);
            assertTrue(gap <= 6.0, "gap " + gap);
        }
    }

    @Test
    void aBeamOnALevelLineKeepsToTheFloorUnderItAndNeverRisesToIt() {
        assertEquals(12.0 + SearchlightRule.FLOOR_CLEARANCE, SearchlightRule.hover(30.0, 12.0), 1e-9);
        assertEquals(5.0, SearchlightRule.hover(5.0, 12.0), 1e-9);
    }

    @Test
    void onlyALensLookingRoughlyLevelIsLevel() {
        assertTrue(SearchlightRule.level(1, 0, 0));
        assertTrue(SearchlightRule.level(0, -0.3, 1));
        assertFalse(SearchlightRule.level(0, 1, 0));
        assertFalse(SearchlightRule.level(0, -1, 0));
    }
}
