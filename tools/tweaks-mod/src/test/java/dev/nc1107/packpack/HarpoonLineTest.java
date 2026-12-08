package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import dev.nc1107.packpack.HarpoonLine.Phase;
import net.minecraft.world.phys.Vec3;
import org.junit.jupiter.api.Test;

class HarpoonLineTest {

    @Test
    void aHookedFishIsReeledAndEverythingElseIsWoundIn() {
        assertEquals(Phase.REELING, HarpoonLine.onUse(Phase.HOOKED));
        assertEquals(Phase.RETRACTING, HarpoonLine.onUse(Phase.FLYING));
        assertEquals(Phase.RETRACTING, HarpoonLine.onUse(Phase.STUCK));
        assertEquals(Phase.RETRACTING, HarpoonLine.onUse(Phase.REELING));
        assertEquals(Phase.RETRACTING, HarpoonLine.onUse(Phase.RETRACTING));
    }

    @Test
    void theBoltGivesUpAtItsRangeAndTheLineParts() {
        assertFalse(HarpoonLine.outOfRange(15.9));
        assertTrue(HarpoonLine.outOfRange(16.0));
        assertFalse(HarpoonLine.snapped(24.0));
        assertTrue(HarpoonLine.snapped(24.1));
    }

    @Test
    void aSmallFishIsHookedAndAnythingBiggerIsStruckAndLetGo() {
        assertEquals(Phase.HOOKED, HarpoonLine.onHit(true));
        assertEquals(Phase.RETRACTING, HarpoonLine.onHit(false));
        assertTrue(HarpoonLine.STRIKE_DAMAGE > 0);
    }

    @Test
    void aBoltInABlockWindsItselfBackWithinASecond() {
        assertFalse(HarpoonLine.stuckTimedOut(HarpoonLine.STUCK_TICKS - 1));
        assertTrue(HarpoonLine.stuckTimedOut(HarpoonLine.STUCK_TICKS));
        assertTrue(HarpoonLine.STUCK_TICKS <= 20);
    }

    @Test
    void theBoltFliesTheWholeRangeInAFewTicksWhateverTheWater() {
        int ticks = (int) Math.ceil(HarpoonLine.RANGE / HarpoonLine.FLIGHT_SPEED);
        assertTrue(ticks <= 8, "ticks " + ticks);
    }

    @Test
    void onlySmallWaterAnimalsAreHooked() {
        assertTrue(HarpoonLine.huntable(true, false, 3.0));
        assertTrue(HarpoonLine.huntable(true, false, HarpoonLine.MAX_QUARRY_HEALTH));
        assertFalse(HarpoonLine.huntable(true, false, 30.0), "a shark");
        assertFalse(HarpoonLine.huntable(true, true, 3.0), "an enlarged animal");
        assertFalse(HarpoonLine.huntable(false, false, 3.0), "a mob that is not on the list");
    }

    @Test
    void reelingBringsAFishToTheDiverAndNeverPastHim() {
        Vec3 diver = new Vec3(10, 0, 0);
        Vec3 fish = new Vec3(-6, 2, 3);
        int ticks = 0;
        while (!HarpoonLine.landed(fish.distanceTo(diver)) && ticks < HarpoonLine.REEL_TICKS) {
            Vec3 before = fish;
            fish = fish.add(HarpoonLine.stepToward(fish, diver, HarpoonLine.REEL_SPEED));
            assertTrue(fish.distanceTo(diver) < before.distanceTo(diver));
            ticks++;
        }
        assertTrue(HarpoonLine.landed(fish.distanceTo(diver)));
        assertFalse(HarpoonLine.reelTimedOut(ticks), "reeled in " + ticks + " ticks");
    }

    @Test
    void aStepNearTheDiverStopsOnHim() {
        Vec3 diver = new Vec3(1, 1, 1);
        assertEquals(diver, new Vec3(0.2, 1, 1).add(HarpoonLine.stepToward(new Vec3(0.2, 1, 1), diver, 3.0)));
        assertEquals(Vec3.ZERO, HarpoonLine.stepToward(diver, diver, 1.0));
    }

    @Test
    void theLongestReelLeavesTimeToLandFromTheLeash() {
        int ticks = (int) Math.ceil((HarpoonLine.LEASH - HarpoonLine.LANDED) / HarpoonLine.REEL_SPEED);
        assertTrue(ticks < HarpoonLine.REEL_TICKS, "ticks " + ticks);
    }

    @Test
    void theReelGivesUpAfterItsTicks() {
        assertFalse(HarpoonLine.reelTimedOut(HarpoonLine.REEL_TICKS - 1));
        assertTrue(HarpoonLine.reelTimedOut(HarpoonLine.REEL_TICKS));
    }
}
