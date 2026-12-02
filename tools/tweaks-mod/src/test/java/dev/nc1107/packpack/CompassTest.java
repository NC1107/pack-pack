package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertEquals;

import org.junit.jupiter.api.Test;

class CompassTest {

    @Test
    void northIsTowardsMinusZAndEastTowardsPlusX() {
        assertEquals(0, Compass.bearing(0, -10));
        assertEquals(90, Compass.bearing(10, 0));
        assertEquals(180, Compass.bearing(0, 10));
        assertEquals(270, Compass.bearing(-10, 0));
        assertEquals(45, Compass.bearing(10, -10));
        assertEquals(315, Compass.bearing(-10, -10));
    }

    @Test
    void pointsNameTheEightWinds() {
        assertEquals("north", Compass.point(0));
        assertEquals("north", Compass.point(359));
        assertEquals("north-east", Compass.point(45));
        assertEquals("east", Compass.point(100));
        assertEquals("south-west", Compass.point(225));
        assertEquals("north-west", Compass.point(330));
    }

    @Test
    void describeReadsDistanceNameAndPaddedBearing() {
        assertEquals("30 blocks to the east, bearing 090", Compass.describe(0, 0, 30, 0));
        assertEquals("1 block to the south, bearing 180", Compass.describe(5, 5, 5, 6));
        assertEquals("100 blocks to the north-west, bearing 315", Compass.describe(100, 100, 100 - 70.71, 100 - 70.71));
        assertEquals("right here", Compass.describe(1, 1, 1.2, 0.8));
    }

    @Test
    void directionNamesThePointOrNothingOnTheSameBlock() {
        assertEquals(java.util.Optional.of("south-east"), Compass.direction(0, 0, 10, 10));
        assertEquals(java.util.Optional.empty(), Compass.direction(1, 1, 1.2, 0.8));
    }
}
