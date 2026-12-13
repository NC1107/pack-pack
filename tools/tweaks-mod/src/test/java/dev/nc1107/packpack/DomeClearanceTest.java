package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import net.minecraft.core.BlockPos;
import net.minecraft.world.level.ChunkPos;
import org.junit.jupiter.api.Test;

class DomeClearanceTest {

    private static final BlockPos DOME = new BlockPos(640, -56, 128);

    @Test
    void aStartOnTheSlopeOfTheBasinIsRefused() {
        assertTrue(DomeClearance.near(new ChunkPos(40, 8), DOME));
        // 250 blocks west, inside the 336 block rim
        assertTrue(DomeClearance.near(new ChunkPos(24, 8), DOME));
    }

    @Test
    void aStartFarOutOnThePlainIsKept() {
        assertFalse(DomeClearance.near(new ChunkPos(12, 8), DOME));
        assertFalse(DomeClearance.near(new ChunkPos(40, -20), DOME));
    }

    @Test
    void theClearanceCoversTheBasinRim() {
        assertTrue(DomeClearance.CLEARANCE > 336);
    }
}
