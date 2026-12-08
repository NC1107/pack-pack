package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.util.Optional;
import org.junit.jupiter.api.Test;

class StartBiomeTest {

    @Test
    void theStartAndTheWrecksAreNearAndTheFirstDomeIsNot() {
        assertTrue(StartBiome.near(0, 0));
        assertTrue(StartBiome.near(-120 >> 2, 70 >> 2), "the council courier");
        assertFalse(StartBiome.near(648 >> 2, 136 >> 2), "the first dome keeps whatever the climate gives it");
        assertTrue(StartBiome.near((StartBiome.RADIUS - 4) >> 2, 0));
        assertFalse(StartBiome.near((StartBiome.RADIUS + 4) >> 2, 0));
    }

    @Test
    void onlyFrozenOceansThawAndEachKeepsItsDepthClass() {
        assertEquals(Optional.of("minecraft:cold_ocean"), StartBiome.thawed("minecraft:frozen_ocean"));
        assertEquals(Optional.of("minecraft:deep_cold_ocean"), StartBiome.thawed("minecraft:deep_frozen_ocean"));
        for (String other : new String[]{"minecraft:cold_ocean", "minecraft:deep_ocean", "minecraft:warm_ocean", "minecraft:plains"}) {
            assertTrue(StartBiome.thawed(other).isEmpty(), other);
        }
    }
}
