package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertArrayEquals;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

import org.junit.jupiter.api.Test;

class ToxicTintTest {

    /** Vanilla's overworld sky at noon, 0x78a7ff. */
    private static final float[] NOON_SKY = {0x78 / 255f, 0xa7 / 255f, 1.0f};

    @Test
    void aRepairedWorldHasVanillasSky() {
        assertArrayEquals(NOON_SKY, ToxicTint.sky(NOON_SKY[0], NOON_SKY[1], NOON_SKY[2], 0.0f), 1e-6f);
        assertArrayEquals(NOON_SKY, ToxicTint.sunlight(NOON_SKY[0], NOON_SKY[1], NOON_SKY[2], 0.0f), 1e-6f);
    }

    @Test
    void aToxicSkyIsAHazyOliveALittleDimmer() {
        float[] sky = ToxicTint.sky(NOON_SKY[0], NOON_SKY[1], NOON_SKY[2], 1.0f);
        assertTrue(sky[0] > sky[2] && sky[1] > sky[2], "red and green over blue");
        assertEquals(ToxicTint.SKY_BRIGHTNESS, Math.max(sky[0], Math.max(sky[1], sky[2])), 0.1f);
    }

    @Test
    void theNightSkyStaysDark() {
        assertArrayEquals(new float[]{0.0f, 0.0f, 0.0f}, ToxicTint.sky(0.0f, 0.0f, 0.0f, 1.0f), 1e-6f);
    }

    @Test
    void toxicSunlightIsYellowed() {
        float[] light = ToxicTint.sunlight(1.0f, 1.0f, 1.0f, 1.0f);
        assertEquals(1.0f, light[0], 1e-6f);
        assertTrue(light[2] < light[1] && light[1] < light[0]);
    }
}
