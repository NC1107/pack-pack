package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.util.HashSet;
import java.util.List;
import java.util.Set;
import java.util.function.Predicate;
import java.util.function.ToIntFunction;
import net.minecraft.core.BlockPos;
import org.junit.jupiter.api.Test;

class HullCutTest {
    /** A 5 by 5 by 5 box of plating around a 3 by 3 by 3 cabin, at the origin. */
    private static final int SIZE = 4;
    private static final BlockPos SIDE_PLATE = new BlockPos(0, 2, 2);
    private static final BlockPos OUTSIDE_IT = new BlockPos(-1, 2, 2);
    private static final BlockPos FURNITURE = new BlockPos(2, 1, 2);

    private static boolean inBox(BlockPos p) {
        return p.getX() >= 0 && p.getX() <= SIZE && p.getY() >= 0 && p.getY() <= SIZE && p.getZ() >= 0 && p.getZ() <= SIZE;
    }

    private static HullCut.Compartment cabin(boolean sealed) {
        Set<BlockPos> hull = new HashSet<>();
        Set<BlockPos> internal = new HashSet<>();
        for (BlockPos p : BlockPos.betweenClosed(0, 0, 0, SIZE, SIZE, SIZE)) {
            boolean edge = p.getX() == 0 || p.getX() == SIZE || p.getY() == 0 || p.getY() == SIZE || p.getZ() == 0 || p.getZ() == SIZE;
            (edge ? hull : internal).add(p.immutable());
        }
        return new HullCut.Compartment(sealed, hull, internal);
    }

    /** Depth in metres with the cabin's floor, y 1, at {@code floor}: a metre deeper for every block lower. */
    private static ToIntFunction<BlockPos> floorAt(int floor) {
        return p -> floor + 1 - p.getY();
    }

    private static HullCut.Verdict judge(BlockPos cell, Predicate<BlockPos> within, List<HullCut.Compartment> compartments, int floor) {
        return HullCut.judge(cell, within, compartments, floorAt(floor));
    }

    @Test
    void aPlateWithTheSeaBehindItStaysAtDepth() {
        HullCut.Verdict verdict = judge(SIDE_PLATE, HullCutTest::inBox, List.of(cabin(true)), 186);
        assertEquals(HullCut.Cut.FLOODS, verdict.cut());
        assertTrue(verdict.cut().refused());
        assertEquals(186, verdict.depth(), "the deepest cell it opens is the cabin's floor");
    }

    @Test
    void theDepthIsTheDeepestCellOpenedNotThePlate() {
        BlockPos roof = new BlockPos(2, SIZE, 2);
        HullCut.Verdict verdict = judge(roof, HullCutTest::inBox, List.of(cabin(true)), HullCut.SAFE_DEPTH_M + 1);
        assertEquals(HullCut.Cut.FLOODS, verdict.cut(), "a roof plate near the surface still floods the floor below it");
    }

    @Test
    void aShallowCabinCanBeOpenedRightUpToTheSafeDepth() {
        HullCut.Verdict at = judge(SIDE_PLATE, HullCutTest::inBox, List.of(cabin(true)), HullCut.SAFE_DEPTH_M);
        assertEquals(HullCut.Cut.SHALLOW, at.cut());
        assertFalse(at.cut().refused());
        assertTrue(judge(SIDE_PLATE, HullCutTest::inBox, List.of(cabin(true)), HullCut.SAFE_DEPTH_M + 1).cut().refused());
    }

    @Test
    void platingInTheOutsideFirstMakesTheCutFree() {
        Predicate<BlockPos> enclosed = p -> inBox(p) || p.equals(OUTSIDE_IT);
        HullCut.Verdict verdict = judge(SIDE_PLATE, enclosed, List.of(cabin(true)), 186);
        assertEquals(HullCut.Cut.FREE, verdict.cut());
    }

    @Test
    void furnitureInsideTheCabinIsFree() {
        assertEquals(HullCut.Cut.FREE, judge(FURNITURE, HullCutTest::inBox, List.of(cabin(true)), 186).cut());
    }

    @Test
    void aWallBetweenTwoSealedRoomsIsFree() {
        BlockPos bulkhead = new BlockPos(SIZE, 2, 2);
        Predicate<BlockPos> twoRooms = p -> inBox(p) || inBox(p.offset(-SIZE, 0, 0));
        HullCut.Compartment aft = cabin(true);
        Set<BlockPos> foreHull = new HashSet<>();
        aft.hull().forEach(p -> foreHull.add(p.offset(SIZE, 0, 0)));
        Set<BlockPos> foreInternal = new HashSet<>();
        aft.internal().forEach(p -> foreInternal.add(p.offset(SIZE, 0, 0)));
        HullCut.Compartment fore = new HullCut.Compartment(true, foreHull, foreInternal);
        assertEquals(HullCut.Cut.FREE, judge(bulkhead, twoRooms, List.of(aft, fore), 186).cut());
    }

    @Test
    void aHullThatHoldsNoSealedAirIsFree() {
        assertEquals(HullCut.Cut.FREE, judge(SIDE_PLATE, HullCutTest::inBox, List.of(cabin(false)), 186).cut());
        assertEquals(HullCut.Cut.FREE, judge(SIDE_PLATE, HullCutTest::inBox, List.of(), 186).cut());
    }

    @Test
    void unreadableIsRefused() {
        assertTrue(HullCut.Verdict.UNREADABLE.cut().refused());
    }

    @Test
    void depthIsMeasuredTheWayDeepSeasMeasuresAHullBlock() {
        assertEquals(186, HullCut.depth(186, 100.4, 100.5), "the cell level with her pose is at her depth");
        assertEquals(193, HullCut.depth(186, 100.4, 93.5), "seven blocks lower is seven metres deeper");
        assertEquals(186, HullCut.depth(186, 99.6, 100.5), "her pose height is rounded, as Deep Seas rounds it");
    }

    @Test
    void theSafeDepthIsWhereTheWeakestBlockOnTheWeakestShapeStillHolds() {
        assertEquals(7, HullCut.SAFE_DEPTH_M);
        assertTrue(HullCut.SAFE_DEPTH_M <= HullCut.WEAKEST_RATING_M * HullCut.SHAPE_FACTOR_MIN);
    }
}
