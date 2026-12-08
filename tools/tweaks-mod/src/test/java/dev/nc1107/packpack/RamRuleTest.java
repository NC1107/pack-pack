package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.util.List;
import java.util.Set;
import net.minecraft.core.BlockPos;
import org.junit.jupiter.api.Test;

class RamRuleTest {

    @Test
    void bumpsLandingsAndRestingContactCrackNothing() {
        for (double speed : new double[]{0.0, 0.25, 1.0, 1.5, 2.0, RamRule.SAFE_MPS - 1e-6, Double.NaN}) {
            assertEquals(0, RamRule.cellsCracked(speed), "speed " + speed);
        }
    }

    @Test
    void harderHitsCrackMoreBlocksUpToTheCap() {
        assertEquals(1, RamRule.cellsCracked(RamRule.SAFE_MPS));
        assertEquals(1, RamRule.cellsCracked(-RamRule.SAFE_MPS), "Sable's sign is the side, not the strength");
        assertEquals(2, RamRule.cellsCracked(RamRule.SAFE_MPS + RamRule.STEP_MPS));
        int previous = 0;
        for (double speed = RamRule.SAFE_MPS; speed < 20; speed += 0.1) {
            int cells = RamRule.cellsCracked(speed);
            assertTrue(cells >= previous, "never fewer cracks for a harder hit, at " + speed);
            previous = cells;
        }
        assertEquals(RamRule.MAX_CELLS, RamRule.cellsCracked(50.0));
    }

    @Test
    void aRamCountsOnceWhileItsHitsBounce() {
        assertTrue(RamRule.coolingDown(100, 100));
        assertTrue(RamRule.coolingDown(100, 100 + RamRule.COOLDOWN_TICKS - 1));
        assertFalse(RamRule.coolingDown(100, 100 + RamRule.COOLDOWN_TICKS));
    }

    @Test
    void theHitBlockCracksFirstThenTheNearestHullAroundIt() {
        BlockPos hit = new BlockPos(10, 5, 0);
        Set<BlockPos> hull = Set.of(hit, hit.above(), hit.below(), hit.north(), hit.south(), hit.above().north(),
                hit.east(2), hit.offset(5, 0, 0));
        List<BlockPos> cells = RamRule.impactCells(hit, 4, hull::contains);
        assertEquals(4, cells.size());
        assertEquals(hit, cells.get(0));
        assertTrue(Set.of(hit.above(), hit.below(), hit.north(), hit.south()).containsAll(cells.subList(1, 4)),
                "face neighbours come before diagonals and farther blocks: " + cells);
        assertEquals(cells, RamRule.impactCells(hit, 4, hull::contains), "the same hit cracks the same blocks");
    }

    @Test
    void onlyHullBlocksWithinReachCrack() {
        BlockPos hit = new BlockPos(0, 0, 0);
        List<BlockPos> cells = RamRule.impactCells(hit, RamRule.MAX_CELLS, Set.of(hit, new BlockPos(9, 0, 0))::contains);
        assertEquals(List.of(hit), cells);
        assertEquals(List.of(), RamRule.impactCells(hit, 0, p -> true));
    }

    @Test
    void aRamStopsAtTheLastCrack() {
        assertFalse(RamRule.crackedThrough(0));
        assertFalse(RamRule.crackedThrough(RamRule.LAST_CRACK - 1));
        assertTrue(RamRule.crackedThrough(RamRule.LAST_CRACK));
    }

    @Test
    void everyCrackLowersTheDepthABlockHolds() {
        assertEquals(400, RamRule.crackedRating(400, 0));
        assertEquals(340, RamRule.crackedRating(400, 1));
        assertEquals(280, RamRule.crackedRating(400, 2));
        assertEquals(220, RamRule.crackedRating(400, RamRule.LAST_CRACK));
        assertEquals(220, RamRule.crackedRating(400, RamRule.LAST_CRACK + 1));
        assertEquals(1, RamRule.crackedRating(1, RamRule.LAST_CRACK));
    }

    @Test
    void relicPlatingAtItsLastCrackStillHoldsTheStartFloorButNotTheTrenches() {
        int lastCrack = RamRule.crackedRating(400, RamRule.LAST_CRACK);
        assertTrue(lastCrack > 200);
        assertTrue(lastCrack < 240);
    }
}
