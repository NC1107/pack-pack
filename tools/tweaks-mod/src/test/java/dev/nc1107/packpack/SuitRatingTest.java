package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

import org.junit.jupiter.api.Test;

class SuitRatingTest {
    private static final int PLAIN_FLOOR_Y = -14;

    private static double eyeDepthOnFloor(int firstWaterY) {
        return WorldLayers.SEA_LEVEL + 1 - (firstWaterY + SuitRating.EYE_HEIGHT);
    }

    @Test
    void theCopperSuitIsSentNoThoughtOnThePlainItIsRatedFor() {
        double onThePlain = eyeDepthOnFloor(PLAIN_FLOOR_Y);
        assertTrue(onThePlain < SuitRating.DEPTH_METRES, "the plain is inside the rating: " + onThePlain);
        assertTrue(SuitRating.thoughtDepth(SuitRating.DEPTH_METRES) > onThePlain,
                "the thought at " + SuitRating.thoughtDepth(SuitRating.DEPTH_METRES) + " m must not fire on the plain at " + onThePlain + " m");
    }

    @Test
    void theSteelLinedSuitIsSentNoThoughtInTheChamberItIsRatedFor() {
        double onTheChamberFloor = eyeDepthOnFloor(WorldLayers.VENT_FLOOR_Y);
        assertTrue(SuitRating.thoughtDepth(SuitRating.STEEL_DEPTH_METRES) > onTheChamberFloor);
    }

    @Test
    void theThoughtStillComesBeforeTheCrushOfEveryRating() {
        for (int limit : new int[] {SuitRating.UNSUITED_DEPTH_METRES, SuitRating.DEPTH_METRES, SuitRating.STEEL_DEPTH_METRES}) {
            assertTrue(SuitRating.thoughtDepth(limit) < limit);
            assertTrue(limit - SuitRating.thoughtDepth(limit) >= 3, "a few metres of warning at " + limit);
        }
        assertEquals(0.97, SuitRating.THOUGHT_SHARE);
    }
}
