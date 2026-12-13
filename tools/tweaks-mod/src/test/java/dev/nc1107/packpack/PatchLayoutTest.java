package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.util.List;
import net.minecraft.util.RandomSource;
import net.minecraft.world.level.ChunkPos;
import net.minecraft.world.level.levelgen.structure.BoundingBox;
import org.junit.jupiter.api.Test;

class PatchLayoutTest {

    private static final BoundingBox SHIP = new BoundingBox(100, -20, 200, 124, -10, 210);

    @Test
    void everyChunkWorksOutTheSameSpotsForAStructure() {
        assertEquals(PatchLayout.spots(SHIP, 2, 4), PatchLayout.spots(SHIP, 2, 4));
    }

    @Test
    void aStructureGetsAsManyPatchesAsTheConfigAllows() {
        for (int x = 0; x < 50; x++) {
            int count = PatchLayout.spots(new BoundingBox(x * 31, -20, x * 17, x * 31 + 20, -10, x * 17 + 9), 2, 4).size();
            assertTrue(count >= 2 && count <= 4, "patches " + count);
        }
    }

    @Test
    void everySpotLiesJustOutsideTheFootprint() {
        for (int x = 0; x < 200; x++) {
            BoundingBox box = new BoundingBox(x * 13, -20, -x * 7, x * 13 + 24, -10, -x * 7 + 10);
            for (PatchLayout.Spot spot : PatchLayout.spots(box, 4, 4)) {
                int outsideX = Math.max(Math.max(box.minX() - spot.x(), spot.x() - box.maxX()), 0);
                int outsideZ = Math.max(Math.max(box.minZ() - spot.z(), spot.z() - box.maxZ()), 0);
                int away = Math.max(outsideX, outsideZ);
                assertTrue(away >= PatchLayout.MIN_OUTSIDE && away <= PatchLayout.MAX_OUTSIDE, "away " + away);
            }
        }
    }

    @Test
    void aPatchIsAFewBlocksWideWithItsCentreAlwaysThere() {
        for (int r = 1; r <= 3; r++) {
            int radius = r;
            for (long seed = 0; seed < 50; seed++) {
                List<int[]> cells = PatchLayout.shape(radius, RandomSource.create(seed));
                assertTrue(cells.stream().anyMatch(c -> c[0] == 0 && c[1] == 0));
                assertTrue(cells.stream().allMatch(c -> Math.abs(c[0]) <= radius && Math.abs(c[1]) <= radius));
            }
        }
    }

    @Test
    void aPatchIsOneToThreeBlocksDeep() {
        for (long seed = 0; seed < 200; seed++) {
            int depth = PatchLayout.depthAt(0, 0, RandomSource.create(seed));
            int rim = PatchLayout.depthAt(2, 1, RandomSource.create(seed));
            assertTrue(depth >= 1 && depth <= 3 && rim >= 1 && rim <= 2);
        }
    }

    @Test
    void theStartSiteStaysPlain() {
        assertTrue(PatchLayout.nearStart(new ChunkPos(0, 0)));
        assertTrue(PatchLayout.nearStart(new ChunkPos(-2, 1)));
        assertFalse(PatchLayout.nearStart(new ChunkPos(8, 0)));
        assertFalse(PatchLayout.nearStart(new ChunkPos(0, -8)));
    }
}
