package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import net.minecraft.core.BlockPos;
import org.junit.jupiter.api.Test;

class FishTrapRuleTest {

    @Test
    void aBaitedTrapGivesAFishEveryFewMinutesAndAnUnbaitedOneEveryTenOrSo() {
        double baited = FishTrapRule.meanMinutesBetweenFish(FishTrapRule.chance(true, 0), FishTrapRule.ATTEMPT_TICKS);
        double bare = FishTrapRule.meanMinutesBetweenFish(FishTrapRule.chance(false, 0), FishTrapRule.ATTEMPT_TICKS);
        assertEquals(3.0, baited, 0.01);
        assertEquals(10.0, bare, 0.01);
    }

    @Test
    void baitIsWorthMoreThanNone() {
        assertTrue(FishTrapRule.chance(true, 0) > FishTrapRule.chance(false, 0));
    }

    @Test
    void aClusterOfTrapsCatchesNoMoreThanOne() {
        for (int traps = 1; traps <= 200; traps++) {
            double together = traps * FishTrapRule.chance(true, traps - 1);
            assertEquals(FishTrapRule.chance(true, 0), together, 1e-9, traps + " traps");
        }
    }

    @Test
    void onlyTrapsWithinTheCrowdRadiusCount() {
        TrapSet set = new TrapSet();
        BlockPos centre = new BlockPos(0, 0, 0);
        int reach = FishTrapRule.CROWD_RADIUS;
        set.add(centre);
        set.add(new BlockPos(reach, -reach, reach));
        set.add(new BlockPos(reach + 1, 0, 0));
        set.add(new BlockPos(0, 0, -reach - 1));
        assertEquals(1, set.neighbours(centre, reach));
        set.remove(new BlockPos(reach, -reach, reach));
        assertEquals(0, set.neighbours(centre, reach));
    }

    @Test
    void aTrapNeedsWaterAroundItAndOverIt() {
        assertTrue(FishTrapRule.canFish(true, true));
        assertFalse(FishTrapRule.canFish(false, true));
        assertFalse(FishTrapRule.canFish(true, false));
        assertFalse(FishTrapRule.canFish(false, false));
    }

    @Test
    void anAttemptComesOnceEveryIntervalOnTheTrapsOwnPhase() {
        int interval = FishTrapRule.ATTEMPT_TICKS;
        long phase = 12345L;
        int attempts = 0;
        for (long tick = 0; tick < interval * 10L; tick++) {
            if (FishTrapRule.attemptsAt(tick, phase, interval)) {
                attempts++;
            }
        }
        assertEquals(10, attempts);
        assertTrue(FishTrapRule.attemptsAt(interval - phase % interval, phase, interval));
        assertTrue(FishTrapRule.attemptsAt(5, -5, interval));
    }

    @Test
    void aRollBelowTheChanceCatches() {
        assertTrue(FishTrapRule.catches(0.2, 0.19));
        assertFalse(FishTrapRule.catches(0.2, 0.2));
        assertFalse(FishTrapRule.catches(0.0, 0.0));
    }

    @Test
    void theSlotsAreOneBaitAndTheCatch() {
        assertEquals(FishTrapRule.CATCH_SLOTS + 1, FishTrapRule.SLOTS);
        assertEquals(0, FishTrapRule.BAIT_SLOT);
    }
}
