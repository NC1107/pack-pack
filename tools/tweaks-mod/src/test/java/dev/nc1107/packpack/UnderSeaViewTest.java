package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertArrayEquals;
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
}
