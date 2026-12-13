package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertArrayEquals;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import org.junit.jupiter.api.Test;

class UnderSeaViewTest {

    private static final int SURFACE = 187;

    @Test
    void theCabinOnTheSeaFloorSeesTheSea() {
        assertTrue(UnderSeaView.applies(false, true, true, -4.4, SURFACE));
    }

    @Test
    void aSwimmerKeepsVanillasOwnWaterFog() {
        assertFalse(UnderSeaView.applies(true, true, true, -4.4, SURFACE));
    }

    @Test
    void aBoatAtTheSurfaceKeepsItsSky() {
        assertFalse(UnderSeaView.applies(false, true, true, SURFACE + 0.6, SURFACE));
        assertFalse(UnderSeaView.applies(false, true, true, SURFACE - UnderSeaView.MIN_DEPTH_BLOCKS + 0.5, SURFACE));
        assertTrue(UnderSeaView.applies(false, true, true, SURFACE - UnderSeaView.MIN_DEPTH_BLOCKS, SURFACE));
    }

    @Test
    void landAndOtherDimensionsKeepTheirSky() {
        assertFalse(UnderSeaView.applies(false, true, false, 40.0, 90));
        assertFalse(UnderSeaView.applies(false, false, true, -4.4, SURFACE));
    }

    @Test
    void theColourIsTheWaterFogAtFullWaterVision() {
        // DEEP_WATER_COLOR of tools/build_worldgen.py, 0x0b3c6b: its brightest channel goes to one, the hue stays.
        float[] colour = UnderSeaView.adaptedColour(0x0b3c6b);
        assertArrayEquals(new float[]{11f / 107f, 60f / 107f, 1.0f}, colour, 1e-6f);
    }

    @Test
    void aColourWithABlackChannelIsLeftAsItIs() {
        assertArrayEquals(new float[]{0.0f, 0.0f, 1.0f}, UnderSeaView.adaptedColour(0x0000ff), 1e-6f);
    }

    private static final float[] DEEP_BLUE = UnderSeaView.adaptedColour(0x0b3c6b);
    private static final float NOON = 0.0f;
    private static final float MIDNIGHT = 0.5f;

    @Test
    void aSwimmerIsUnderTheSeaTooSoItSeesNoCloudsOrSky() {
        assertTrue(UnderSeaView.underTheSea(true, true, -4.4, SURFACE));
        assertFalse(UnderSeaView.underTheSea(true, true, SURFACE - 1.0, SURFACE));
        assertFalse(UnderSeaView.underTheSea(false, true, -4.4, SURFACE));
    }

    @Test
    void theDaylightIsFullAtNoonAndGoneAtMidnight() {
        assertEquals(1.0f, UnderSeaView.daylight(NOON), 1e-6f);
        assertEquals(0.0f, UnderSeaView.daylight(MIDNIGHT), 1e-6f);
    }

    @Test
    void theDeepSeaIsTheSameBlueByDayAndDarkerAtNight() {
        float[] noon = UnderSeaView.seaColour(DEEP_BLUE, 1.0f, 1.0f, 190.0);
        float[] midnight = UnderSeaView.seaColour(DEEP_BLUE, 0.0f, 1.0f, 190.0);
        assertArrayEquals(DEEP_BLUE, noon, 1e-6f);
        assertEquals(DEEP_BLUE[2] * UnderSeaView.NIGHT_BRIGHTNESS, midnight[2], 1e-6f);
    }

    @Test
    void onlyTheWaterNearTheSurfaceTakesTheToxicSkysGreen() {
        float[] nearSurface = UnderSeaView.seaColour(DEEP_BLUE, 1.0f, 1.0f, UnderSeaView.MIN_DEPTH_BLOCKS);
        float[] clean = UnderSeaView.seaColour(DEEP_BLUE, 1.0f, 0.0f, UnderSeaView.MIN_DEPTH_BLOCKS);
        assertTrue(nearSurface[1] / nearSurface[2] > DEEP_BLUE[1] / DEEP_BLUE[2] + 0.1f);
        assertArrayEquals(DEEP_BLUE, clean, 1e-6f);
    }

    @Test
    void overheadIsBrighterThanTheHorizonAndGreenerUnderAToxicSky() {
        float[] clean = UnderSeaView.zenithColour(DEEP_BLUE, 1.0f, 0.0f);
        float[] toxic = UnderSeaView.zenithColour(DEEP_BLUE, 1.0f, 1.0f);
        assertTrue(clean[0] + clean[1] + clean[2] > DEEP_BLUE[0] + DEEP_BLUE[1] + DEEP_BLUE[2]);
        assertTrue(toxic[1] / toxic[2] > clean[1] / clean[2]);
    }

    @Test
    void overheadIsDarkerAtNight() {
        float[] noon = UnderSeaView.zenithColour(UnderSeaView.seaColour(DEEP_BLUE, 1.0f, 1.0f, 190.0), 1.0f, 1.0f);
        float[] midnight = UnderSeaView.zenithColour(UnderSeaView.seaColour(DEEP_BLUE, 0.0f, 1.0f, 190.0), 0.0f, 1.0f);
        assertTrue(midnight[2] < noon[2] * 0.5f);
    }
}
