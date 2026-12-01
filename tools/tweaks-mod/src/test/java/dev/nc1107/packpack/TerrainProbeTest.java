package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.util.HashSet;
import java.util.Set;
import org.junit.jupiter.api.Test;

class TerrainProbeTest {

    /** A world that is solid below a height map, with a hole where chunks are not loaded. */
    private static final class FakeColumn implements TerrainProbe.Column {
        final java.util.function.IntBinaryOperator height;
        final Set<Long> unloaded = new HashSet<>();
        int solidReads;

        FakeColumn(java.util.function.IntBinaryOperator height) {
            this.height = height;
        }

        static long key(int x, int z) {
            return ((long) x << 32) ^ (z & 0xffffffffL);
        }

        @Override
        public boolean loaded(int x, int z) {
            return !unloaded.contains(key(x, z));
        }

        @Override
        public boolean solid(int x, int y, int z) {
            solidReads++;
            return y <= height.applyAsInt(x, z);
        }
    }

    private static final int MIN_Y = -64;

    @Test
    void floorTopIsTheHighestSolidBlockUnderTheStart() {
        FakeColumn world = new FakeColumn((x, z) -> -16);
        TerrainProbe.Floor floor = TerrainProbe.floorTop(world, 3, 4, 190, MIN_Y);
        assertEquals(-16, floor.y());
        assertFalse(floor.unloaded());
    }

    @Test
    void floorTopStartingInsideTheFloorFindsThatBlock() {
        FakeColumn world = new FakeColumn((x, z) -> 40);
        assertEquals(30, TerrainProbe.floorTop(world, 0, 0, 30, MIN_Y).y());
    }

    @Test
    void floorTopOfAnOpenColumnIsNoFloor() {
        FakeColumn world = new FakeColumn((x, z) -> MIN_Y - 1);
        TerrainProbe.Floor floor = TerrainProbe.floorTop(world, 0, 0, 100, MIN_Y);
        assertFalse(floor.found());
        assertFalse(floor.unloaded());
    }

    @Test
    void floorTopDoesNotReadAnUnloadedColumn() {
        FakeColumn world = new FakeColumn((x, z) -> -16);
        world.unloaded.add(FakeColumn.key(5, 5));
        TerrainProbe.Floor floor = TerrainProbe.floorTop(world, 5, 5, 100, MIN_Y);
        assertTrue(floor.unloaded());
        assertFalse(floor.found());
        assertEquals(0, world.solidReads);
    }

    @Test
    void aRidgeAheadIsTheHighestFloorAndWhereItIs() {
        FakeColumn world = new FakeColumn((x, z) -> x >= 20 && x <= 24 ? 30 : -16);
        TerrainProbe.Ahead ahead = TerrainProbe.floorMaxAhead(world, 0.5, 0.5, 1, 0, 48, 2, 5, 11, 190, MIN_Y);
        assertEquals(30, ahead.floorY());
        assertEquals(20, ahead.distance(), 2.0);
        assertFalse(ahead.unloaded());
    }

    @Test
    void aRidgeBehindDoesNotCount() {
        FakeColumn world = new FakeColumn((x, z) -> x <= -5 ? 30 : -16);
        TerrainProbe.Ahead ahead = TerrainProbe.floorMaxAhead(world, 0.5, 0.5, 1, 0, 48, 2, 5, 11, 190, MIN_Y);
        assertEquals(-16, ahead.floorY());
    }

    @Test
    void aSpikeOffToTheSideIsSeenWithinTheBeam() {
        FakeColumn world = new FakeColumn((x, z) -> x == 10 && z >= 4 ? 25 : -16);
        TerrainProbe.Ahead ahead = TerrainProbe.floorMaxAhead(world, 0.5, 0.5, 1, 0, 24, 2, 5, 11, 190, MIN_Y);
        assertEquals(25, ahead.floorY());
    }

    @Test
    void anUnloadedColumnAheadIsFlaggedButTheRestIsStillRead() {
        FakeColumn world = new FakeColumn((x, z) -> -16);
        world.unloaded.add(FakeColumn.key(30, 0));
        TerrainProbe.Ahead ahead = TerrainProbe.floorMaxAhead(world, 0.5, 0.5, 1, 0, 48, 2, 1, 0, 190, MIN_Y);
        assertTrue(ahead.unloaded());
        assertEquals(-16, ahead.floorY());
    }

    @Test
    void aRayStopsAtTheFirstWall() {
        FakeColumn world = new FakeColumn((x, z) -> x >= 12 ? 100 : -16);
        TerrainProbe.Hit hit = TerrainProbe.rayDistance(world, 0.5, 20, 0.5, 1, 0, 48);
        assertTrue(hit.blocked());
        assertEquals(11.5, hit.distance(), 0.5);
    }

    @Test
    void aRayAboveTheWallPasses() {
        FakeColumn world = new FakeColumn((x, z) -> x >= 12 ? 5 : -16);
        TerrainProbe.Hit hit = TerrainProbe.rayDistance(world, 0.5, 20, 0.5, 1, 0, 48);
        assertFalse(hit.blocked());
        assertFalse(hit.unloaded());
    }

    @Test
    void aRayIntoAnUnloadedChunkSaysSo() {
        FakeColumn world = new FakeColumn((x, z) -> -16);
        world.unloaded.add(FakeColumn.key(8, 0));
        TerrainProbe.Hit hit = TerrainProbe.rayDistance(world, 0.5, 20, 0.5, 1, 0, 48);
        assertFalse(hit.blocked());
        assertTrue(hit.unloaded());
    }

    @Test
    void readingsAreReusedForTheCacheWindowAndThenRefreshed() {
        int[] floor = {-16};
        FakeColumn world = new FakeColumn((x, z) -> floor[0]);
        TerrainProbe probe = new TerrainProbe(world);

        assertEquals(-16, probe.floorTop(1, 1, 100, MIN_Y, 0).y());
        int reads = world.solidReads;
        floor[0] = 20;
        assertEquals(-16, probe.floorTop(1, 1, 100, MIN_Y, TerrainProbe.CACHE_TICKS - 1).y());
        assertEquals(reads, world.solidReads);
        assertEquals(20, probe.floorTop(1, 1, 100, MIN_Y, TerrainProbe.CACHE_TICKS).y());
    }

    @Test
    void noFloorDownToAShallowBottomIsNotReusedForADeeperScan() {
        FakeColumn world = new FakeColumn((x, z) -> -40);
        TerrainProbe probe = new TerrainProbe(world);
        assertFalse(probe.floorTop(2, 2, 100, -20, 0).found());
        assertEquals(-40, probe.floorTop(2, 2, 100, MIN_Y, 1).y());
    }

    @Test
    void aFloorBelowTheNewBottomIsNotReused() {
        FakeColumn world = new FakeColumn((x, z) -> -40);
        TerrainProbe probe = new TerrainProbe(world);
        assertEquals(-40, probe.floorTop(3, 3, 100, MIN_Y, 0).y());
        assertFalse(probe.floorTop(3, 3, 100, -20, 1).found());
    }

    @Test
    void noFloorDownToADeepBottomAnswersAShallowerScan() {
        FakeColumn world = new FakeColumn((x, z) -> MIN_Y - 10);
        TerrainProbe probe = new TerrainProbe(world);
        assertFalse(probe.floorTop(4, 4, 100, MIN_Y, 0).found());
        int reads = world.solidReads;
        assertFalse(probe.floorTop(4, 4, 100, -20, 1).found());
        assertEquals(reads, world.solidReads);
    }

    @Test
    void aReadingAboveTheNewStartIsNotReused() {
        FakeColumn world = new FakeColumn((x, z) -> 50);
        TerrainProbe probe = new TerrainProbe(world);
        assertEquals(50, probe.floorTop(0, 0, 100, MIN_Y, 0).y());
        assertEquals(49, probe.floorTop(0, 0, 49, MIN_Y, 1).y());
    }
}
