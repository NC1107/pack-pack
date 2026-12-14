package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import net.minecraft.world.level.Level;
import org.junit.jupiter.api.Test;

class DimensionGateTest {
    @Test
    void theNetherAndTheEndAreShut() {
        assertTrue(DimensionGate.closed(Level.NETHER));
        assertTrue(DimensionGate.closed(Level.END));
    }

    @Test
    void theOverworldStaysOpen() {
        assertFalse(DimensionGate.closed(Level.OVERWORLD));
    }
}
