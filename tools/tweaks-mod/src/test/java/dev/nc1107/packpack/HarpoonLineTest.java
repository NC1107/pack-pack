package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import net.minecraft.world.phys.Vec3;
import org.junit.jupiter.api.Test;

class HarpoonLineTest {

    @Test
    void theBoltGivesUpAtItsRangeAndTheLineParts() {
        assertFalse(HarpoonLine.outOfRange(15.9));
        assertTrue(HarpoonLine.outOfRange(16.0));
        assertFalse(HarpoonLine.snapped(24.0));
        assertTrue(HarpoonLine.snapped(24.1));
    }

    @Test
    void theLineBreaksWhenTheFightLastsTooLong() {
        assertFalse(HarpoonLine.lineTimedOut(HarpoonLine.LINE_TICKS - 1));
        assertTrue(HarpoonLine.lineTimedOut(HarpoonLine.LINE_TICKS));
    }

    @Test
    void theHookStingsButKillsNothingWithFightInIt() {
        assertTrue(HarpoonLine.HOOK_DAMAGE > 0);
        assertTrue(HarpoonLine.HOOK_DAMAGE < 3.0f, "a cod has 3 health and must live to be landed");
    }

    @Test
    void aBoltInABlockWindsItselfBackWithinTwoSeconds() {
        assertFalse(HarpoonLine.stuckTimedOut(HarpoonLine.STUCK_TICKS - 1));
        assertTrue(HarpoonLine.stuckTimedOut(HarpoonLine.STUCK_TICKS));
        assertTrue(HarpoonLine.STUCK_TICKS <= 40);
        assertTrue(HarpoonLine.STUCK_TICKS > HarpoonLine.RECOIL_TICKS, "the diver must have time to use the gun again");
    }

    @Test
    void aDiverFarFromTheBlockIsDrawnStraightToItAtTheReelSpeedIgnoringTheSinking() {
        Vec3 body = new Vec3(0, -10, 0);
        Vec3 block = new Vec3(0, 0, 6);
        Vec3 motion = HarpoonLine.reelMotion(new Vec3(0, -0.2, 0), body, block);
        assertEquals(HarpoonLine.PULL_SPEED, motion.length(), 1.0e-9);
        assertTrue(motion.y > 0, "the pull has to beat the heavy boots, which sink at 0.2 a tick");
        assertTrue(motion.y > 0.2);
    }

    @Test
    void aDiverAtTheBlockIsHeldUpButFreeToSwimSideways() {
        Vec3 block = new Vec3(5, 3, 5);
        Vec3 body = block.add(1.0, 0, 0);
        Vec3 motion = HarpoonLine.reelMotion(new Vec3(0.1, -0.2, -0.05), body, block);
        assertEquals(new Vec3(0.1, 0.0, -0.05), motion);
        assertEquals(new Vec3(0.1, 0.07, 0.0), HarpoonLine.reelMotion(new Vec3(0.1, 0.07, 0.0), body, block));
    }

    @Test
    void theHoldDistanceIsFurtherThanOneTickOfPull() {
        assertTrue(HarpoonLine.HELD_AT > HarpoonLine.PULL_SPEED, "or a diver would be drawn through the block");
    }

    @Test
    void aReelEndsByItselfAfterAWhile() {
        assertFalse(HarpoonLine.reelTimedOut(HarpoonLine.REEL_TICKS - 1));
        assertTrue(HarpoonLine.reelTimedOut(HarpoonLine.REEL_TICKS));
    }

    @Test
    void theBoltFliesTheWholeRangeInAFewTicksWhateverTheWater() {
        int ticks = (int) Math.ceil(HarpoonLine.RANGE / HarpoonLine.FLIGHT_SPEED);
        assertTrue(ticks <= 8, "ticks " + ticks);
    }

    @Test
    void onlySmallFishLand() {
        assertTrue(HarpoonLine.huntable(true, false, 3.0));
        assertTrue(HarpoonLine.huntable(true, false, HarpoonLine.MAX_QUARRY_HEALTH));
        assertFalse(HarpoonLine.huntable(true, false, 30.0), "a shark");
        assertFalse(HarpoonLine.huntable(true, true, 3.0), "an enlarged animal");
        assertFalse(HarpoonLine.huntable(false, false, 3.0), "a mob that is not a fish");
    }

    @Test
    void aBiggerCreatureIsDraggedSlowerTheMoreHealthItHas() {
        double dolphin = HarpoonLine.dragSpeed(false, 10.0);
        double turtle = HarpoonLine.dragSpeed(false, 30.0);
        double bullShark = HarpoonLine.dragSpeed(false, 40.0);
        double whaleShark = HarpoonLine.dragSpeed(false, 400.0);
        assertTrue(HarpoonLine.REEL_SPEED > dolphin && dolphin > turtle && turtle > bullShark && bullShark > whaleShark);
        assertEquals(HarpoonLine.MIN_TUG, whaleShark);
        assertEquals(HarpoonLine.MAX_TUG, HarpoonLine.dragSpeed(false, 1.0), "a small creature that is no fish still fights");
        assertEquals(HarpoonLine.REEL_SPEED, HarpoonLine.dragSpeed(true, 3.0));
    }

    @Test
    void theDragPointsAlongTheLineToTheEyesAndNeverPastThem() {
        Vec3 eyes = new Vec3(10, 1.62, 0);
        Vec3 quarry = new Vec3(-6, 2, 3);
        Vec3 line = eyes.subtract(quarry).normalize();
        int ticks = 0;
        while (!HarpoonLine.landed(quarry.distanceTo(eyes)) && ticks < HarpoonLine.LINE_TICKS) {
            Vec3 step = HarpoonLine.stepToward(quarry, eyes, HarpoonLine.REEL_SPEED);
            assertEquals(0.0, step.subtract(line.scale(step.dot(line))).length(), 1e-9, "no part of the step is across the line");
            quarry = quarry.add(step);
            ticks++;
        }
        assertTrue(HarpoonLine.landed(quarry.distanceTo(eyes)));
    }

    @Test
    void aStepNearTheDiverStopsOnHim() {
        Vec3 diver = new Vec3(1, 1, 1);
        assertEquals(diver, new Vec3(0.2, 1, 1).add(HarpoonLine.stepToward(new Vec3(0.2, 1, 1), diver, 3.0)));
        assertEquals(Vec3.ZERO, HarpoonLine.stepToward(diver, diver, 1.0));
    }

    @Test
    void aFishLandsFromTheLeashLongBeforeTheLineBreaks() {
        int ticks = (int) Math.ceil((HarpoonLine.LEASH - HarpoonLine.LANDED) / HarpoonLine.REEL_SPEED);
        assertTrue(ticks < HarpoonLine.LINE_TICKS / 4, "ticks " + ticks);
    }

    @Test
    void aHeldTurtleComesInFromTheEdgeOfRangeBeforeTheLineBreaks() {
        int ticks = (int) Math.ceil((HarpoonLine.RANGE - HarpoonLine.LANDED) / HarpoonLine.dragSpeed(false, 30.0));
        assertTrue(ticks < HarpoonLine.LINE_TICKS, "ticks " + ticks);
    }
}
