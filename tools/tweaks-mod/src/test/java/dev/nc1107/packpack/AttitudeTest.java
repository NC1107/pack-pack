package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertEquals;

import org.junit.jupiter.api.Test;

class AttitudeTest {
    private static final double[] UP = {0, 1, 0};

    @Test
    void headingIsACompassBearing() {
        assertEquals(0, Attitude.of(new double[]{0, 0, -1}, UP).heading(), 1e-9);
        assertEquals(90, Attitude.of(new double[]{1, 0, 0}, UP).heading(), 1e-9);
        assertEquals(180, Attitude.of(new double[]{0, 0, 1}, UP).heading(), 1e-9);
        assertEquals(270, Attitude.of(new double[]{-1, 0, 0}, UP).heading(), 1e-9);
    }

    @Test
    void theDomeBearingFromTheSpawnIsAboutOneHundredAndTwo() {
        double norm = Math.hypot(575, 127);
        assertEquals(102.5, Attitude.of(new double[]{575 / norm, 0, 127 / norm}, UP).heading(), 0.1);
    }

    @Test
    void yawIsMinecraftsConvention() {
        assertEquals(0, Attitude.of(new double[]{0, 0, 1}, UP).yaw(), 1e-9);
        assertEquals(-90, Attitude.of(new double[]{1, 0, 0}, UP).yaw(), 1e-9);
        assertEquals(90, Attitude.of(new double[]{-1, 0, 0}, UP).yaw(), 1e-9);
    }

    @Test
    void noseUpIsPositivePitch() {
        double s = Math.sqrt(0.5);
        assertEquals(45, Attitude.of(new double[]{s, s, 0}, UP).pitch(), 1e-9);
        assertEquals(-45, Attitude.of(new double[]{s, -s, 0}, UP).pitch(), 1e-9);
    }

    @Test
    void starboardSideDownIsPositiveRoll() {
        // Facing east, starboard is south (+z); tipping starboard down tilts up towards the port side (-z).
        double s = Math.sqrt(0.5);
        assertEquals(45, Attitude.of(new double[]{1, 0, 0}, new double[]{0, s, -s}).roll(), 1e-9);
        assertEquals(-45, Attitude.of(new double[]{1, 0, 0}, new double[]{0, s, s}).roll(), 1e-9);
        assertEquals(0, Attitude.of(new double[]{1, 0, 0}, UP).roll(), 1e-9);
    }
}
