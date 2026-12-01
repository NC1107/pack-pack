package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertArrayEquals;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

import net.minecraft.world.level.ChunkPos;
import org.junit.jupiter.api.Test;

class DomeClearanceTest {

    @Test
    void thePointsAreTheChunkCentreAndAnEvenRingAroundIt() {
        int[][] points = DomeClearance.samplePoints(new ChunkPos(40, -2), DomeClearance.MARGIN);
        assertEquals(9, points.length);
        assertArrayEquals(new int[]{648, -24}, points[0]);
        for (int i = 1; i < points.length; i++) {
            double distance = Math.hypot(points[i][0] - 648, points[i][1] + 24);
            assertEquals(DomeClearance.MARGIN, distance, 1.0, "point " + i);
        }
        assertArrayEquals(new int[]{648 + DomeClearance.MARGIN, -24}, points[1]);
        assertArrayEquals(new int[]{648, -24 + DomeClearance.MARGIN}, points[3]);
        assertArrayEquals(new int[]{648 - DomeClearance.MARGIN, -24}, points[5]);
    }

    @Test
    void aRingOfEightCannotStepOverADome() {
        // The narrowest dome is 62 blocks in radius, and a dome the ring reaches into holds one of its
        // points whenever the gap between neighbouring points is smaller than the dome's diameter.
        double gap = 2 * DomeClearance.MARGIN * Math.sin(Math.PI / 8);
        assertTrue(gap < 2 * 62, "gap " + gap);
    }
}
