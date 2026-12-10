package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertEquals;

import org.junit.jupiter.api.Test;

class HullSideTest {
    /** A hull 30 long (x -15..14), 9 high (y 0..8) and 7 wide (z -3..3), with the bow at +x and starboard at +z. */
    private static String at(int x, int y, int z) {
        return HullSide.of(x, y, z, -15, 0, -3, 14, 8, 3).words();
    }

    @Test
    void theBowIsPlusXAndPortIsMinusZ() {
        assertEquals("port bow", at(14, 4, -3));
        assertEquals("starboard bow", at(12, 4, 3));
        assertEquals("port stern", at(-15, 4, -2));
        assertEquals("starboard midship", at(0, 4, 3));
    }

    @Test
    void theCentrelineIsNamedByHeight() {
        assertEquals("bow", at(14, 4, 0), "a head-on hit on the nose");
        assertEquals("bow keel", at(14, 0, 0));
        assertEquals("midship keel", at(0, 1, 0));
        assertEquals("stern top", at(-15, 8, 0));
    }

    @Test
    void theHullIsCutInThirdsByTheMiddleOfEachCell() {
        assertEquals("port stern", at(-6, 4, -3));
        assertEquals("port midship", at(-5, 4, -3));
        assertEquals("port midship", at(4, 4, -3));
        assertEquals("port bow", at(5, 4, -3));
    }

    @Test
    void anEvenWidthHasNoCentreline() {
        assertEquals("port bow", HullSide.of(9, 0, 0, 0, 0, 0, 9, 2, 1).words());
        assertEquals("starboard bow", HullSide.of(9, 0, 1, 0, 0, 0, 9, 2, 1).words());
    }

    @Test
    void theSidesAreTheLangKeys() {
        HullSide side = HullSide.of(14, 0, 0, -15, 0, -3, 14, 8, 3);
        assertEquals("bow", side.end());
        assertEquals("keel", side.side());
    }
}
