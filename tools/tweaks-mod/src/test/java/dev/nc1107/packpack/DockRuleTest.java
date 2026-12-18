package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import org.junit.jupiter.api.Test;

class DockRuleTest {
    private static final DockRule.Pose BERTH = DockRule.berth(100, 60, 50, -1, 0, DockRule.GAP, 0);

    private static DockRule.Pose at(double dx, double dy, double dz, double yawOff) {
        return new DockRule.Pose(BERTH.x() + dx, BERTH.y() + dy, BERTH.z() + dz, BERTH.yaw() + yawOff);
    }

    @Test
    void theBerthIsTheGapOutFromTheDoorWithTheStarboardSideToTheDome() {
        assertEquals(100.5 - DockRule.GAP, BERTH.x(), 1e-9);
        assertEquals(60.5, BERTH.y(), 1e-9);
        assertEquals(50.5, BERTH.z(), 1e-9);
        double[] bow = DockRule.bow(BERTH.yaw());
        assertEquals(0.0, bow[0], 1e-9);
        assertEquals(1.0, Math.abs(bow[1]), 1e-9);
        double starboardX = -bow[1];
        assertTrue(starboardX > 0, "starboard looks east, at a dome that lies to the east of its door facing west");
    }

    @Test
    void everyFacingGivesAStarboardThatLooksAtTheDome() {
        int[][] outs = {{1, 0}, {-1, 0}, {0, 1}, {0, -1}};
        for (int[] out : outs) {
            DockRule.Pose berth = DockRule.berth(0, 0, 0, out[0], out[1], DockRule.GAP, 0);
            double[] bow = DockRule.bow(berth.yaw());
            double starboardX = -bow[1];
            double starboardZ = bow[0];
            assertEquals(-out[0], Math.round(starboardX), "x for " + out[0] + "," + out[1]);
            assertEquals(-out[1], Math.round(starboardZ), "z for " + out[0] + "," + out[1]);
        }
    }

    @Test
    void aSlowShipNearTheBerthInLineIsAlignedAndAFastOrCrookedOneIsNot() {
        assertTrue(DockRule.aligned(at(2, 1, -1, 0.2), BERTH, 0.5));
        assertFalse(DockRule.aligned(at(5, 0, 0, 0), BERTH, 0.5), "too far off");
        assertFalse(DockRule.aligned(at(0, 6, 0, 0), BERTH, 0.5), "too high");
        assertFalse(DockRule.aligned(at(0, 0, 0, Math.toRadians(45)), BERTH, 0.5), "pointing the wrong way");
        assertFalse(DockRule.aligned(at(0, 0, 0, 0), BERTH, 4.0), "too fast");
    }

    @Test
    void outOfCaptureRangeIsFarWhateverDockSays() {
        assertEquals(DockRule.Phase.FAR, DockRule.phase(at(40, 0, 0, 0), BERTH, 0, true, false, false, true));
    }

    @Test
    void dockOnInRangeAndSlowStartsEasingAndDockOffOnlyShowsAlignment() {
        assertEquals(DockRule.Phase.EASING, DockRule.phase(at(20, 0, 5, 0.5), BERTH, 1.0, true, false, false, true));
        assertEquals(DockRule.Phase.CLOSING, DockRule.phase(at(20, 0, 5, 1.0), BERTH, 1.0, false, false, false, true));
        assertEquals(DockRule.Phase.ALIGNED, DockRule.phase(at(1, 0, 0, 0), BERTH, 1.0, false, false, false, true));
    }

    @Test
    void aSubGoingTooFastIsNotTakenHoldOf() {
        assertEquals(DockRule.Phase.CLOSING, DockRule.phase(at(10, 0, 0, 0), BERTH, 6.0, true, false, false, true));
    }

    @Test
    void heldAndArrivedIsLockedAndLettingGoOfDockReleases() {
        assertEquals(DockRule.Phase.LOCKED, DockRule.phase(BERTH, BERTH, 0, true, true, true, true));
        assertEquals(DockRule.Phase.EASING, DockRule.phase(at(3, 0, 0, 0), BERTH, 0, true, true, false, true));
        assertEquals(DockRule.Phase.ALIGNED, DockRule.phase(BERTH, BERTH, 0, false, true, true, true));
        assertTrue(DockRule.Phase.LOCKED.holding());
        assertFalse(DockRule.Phase.ALIGNED.holding());
    }

    @Test
    void aBerthThatLeavesHullBlocksInTheWorldIsNoBerthWhateverElseHolds() {
        assertEquals(DockRule.Phase.NO_BERTH, DockRule.phase(at(20, 0, 5, 0.5), BERTH, 1.0, true, false, false, false));
        assertEquals(DockRule.Phase.NO_BERTH, DockRule.phase(at(1, 0, 0, 0), BERTH, 0.0, false, false, false, false));
        assertEquals(DockRule.Phase.FAR, DockRule.phase(at(40, 0, 0, 0), BERTH, 0, true, false, false, false), "out of range there is nothing to say yet");
        assertFalse(DockRule.Phase.NO_BERTH.holding());
    }

    @Test
    void whenEveryGapAndLiftIsBlockedThePlanIsNotClearAndKeepsTheFewestContacts() {
        DockRule.Plan plan = DockRule.plan(0, 0, 0, -1, 0, new double[][] {{0, 0, 0}, {1, 0, 0}}, (x, y, z) -> true);
        assertFalse(plan.clear());
        assertEquals(2, plan.contacts());
        assertTrue(DockRule.plan(0, 0, 0, -1, 0, new double[][] {{0, 0, 0}}, (x, y, z) -> false).clear());
    }

    private static double length(DockRule.Pose a, DockRule.Pose b) {
        return Math.sqrt(Math.pow(b.x() - a.x(), 2) + Math.pow(b.y() - a.y(), 2) + Math.pow(b.z() - a.z(), 2));
    }

    @Test
    void theApproachMovesNoFasterThanTheEaseSpeedAndArrivesExactly() {
        DockRule.Pose pose = at(-20, 3, -5, 1.2);
        int steps = 0;
        while (!DockRule.arrived(pose, BERTH) && steps < 10_000) {
            DockRule.Pose next = DockRule.ease(pose, BERTH, -1, 0, 0.05);
            assertTrue(length(pose, next) <= DockRule.EASE_SPEED * 0.05 + 1e-9);
            pose = next;
            steps++;
        }
        assertTrue(DockRule.arrived(pose, BERTH));
    }

    @Test
    void fromOutInTheOpenSheGoesToTheStandoffAtTheBerthsHeightAndThenStraightIn() {
        DockRule.Pose pose = at(-30, 40, -12, 0);
        boolean descendedBesideTheGlass = false;
        for (int step = 0; step < 20_000 && !DockRule.arrived(pose, BERTH); step++) {
            pose = DockRule.ease(pose, BERTH, -1, 0, 0.05);
            double along = -(pose.x() - BERTH.x());
            if (along < DockRule.STANDOFF - DockRule.CORRIDOR - 1e-6 && Math.abs(pose.y() - BERTH.y()) > DockRule.CORRIDOR + 1e-6) {
                descendedBesideTheGlass = true;
            }
            assertTrue(along >= -1e-6, "she never goes past the berth toward the glass");
        }
        assertFalse(descendedBesideTheGlass, "she changes height only out at the standoff");
        assertTrue(DockRule.arrived(pose, BERTH));
    }

    @Test
    void tooCloseAndOffTheLineSheBacksOutBeforeAnythingElse() {
        DockRule.Pose next = DockRule.ease(at(-3, 6, 9, 0), BERTH, -1, 0, 1.0);
        assertEquals(6.0, next.y() - BERTH.y(), 1e-9, "no change of height while close in");
        assertEquals(9.0, next.z() - BERTH.z(), 1e-9);
        assertTrue(next.x() < BERTH.x() - 3, "backing out, away from the glass");
    }

    @Test
    void inLineWithTheBerthAtItsHeightSheGoesStraightIn() {
        DockRule.Pose pose = at(-4, 0.5, -0.5, 0);
        assertEquals(BERTH, DockRule.waypoint(pose, BERTH, -1, 0));
    }

    @Test
    void theHelmOnlyTakesHoldOfASubPointingNearlyBeamOn() {
        assertEquals(DockRule.Phase.CLOSING, DockRule.phase(at(-10, 0, 0, Math.toRadians(80)), BERTH, 0.5, true, false, false, true));
        assertEquals(DockRule.Phase.EASING, DockRule.phase(at(-10, 0, 0, Math.toRadians(40)), BERTH, 0.5, true, false, false, true));
    }

    @Test
    void thePlanTakesTheNearestGapAndLowestLiftThatClearsAndSlidesOutOnlyAsFarAsNeeded() {
        double[][] hull = {{0, 0, 0}, {-1, 0, 6}, {2, -4, 0}};
        DockRule.Plan open = DockRule.plan(100, 60, 50, -1, 0, hull, (x, y, z) -> false);
        assertEquals(new DockRule.Plan(DockRule.GAP, 0.0, 0), open);
        DockRule.Plan wall = DockRule.plan(100, 60, 50, -1, 0, hull, (x, y, z) -> x >= 99 - 3);
        assertEquals(0, wall.contacts());
        assertEquals(7.0, wall.gap(), 1e-9, "the stern-most block (2 beyond the door) is the first to clear the wall at cell 96");
        assertEquals(0.0, wall.lift(), 1e-9);
    }

    @Test
    void aLevelBerthFurtherOutComesBeforeALiftedOneCloserIn() {
        double[][] hull = {{0, 0, 0}};
        // The airlock's pier at the door's height, reaching four blocks out (west) from the door at x 100.
        DockRule.Plan plan = DockRule.plan(100, 60, 50, -1, 0, hull, (x, y, z) -> y < 62 && x >= 96);
        assertEquals(0, plan.contacts());
        assertEquals(0.0, plan.lift(), 1e-9, "her door stays level with the airlock's");
        assertEquals(5.0, plan.gap(), 1e-9);
    }

    @Test
    void thePlanLiftsHerOffAFloorTheKeelWouldLieIn() {
        double[][] hull = {{0, 0, 0}, {0, -4, 0}};
        DockRule.Plan plan = DockRule.plan(100, 60, 50, -1, 0, hull, (x, y, z) -> y <= 58);
        assertEquals(0, plan.contacts());
        assertEquals(3.0, plan.lift(), 1e-9);
    }

    @Test
    void whenNothingClearsThePlanKeepsTheFewestContacts() {
        double[][] hull = {{0, 0, 0}, {0, 0, 6}};
        DockRule.Plan plan = DockRule.plan(100, 60, 50, -1, 0, hull, (x, y, z) -> z >= 56 && z <= 57);
        assertEquals(1, plan.contacts());
    }

    @Test
    void aStandoffPointInsideSomethingSolidMakesHerComeInFromAboveInstead() {
        double[][] hull = {{0, 0, 0}, {0, 0, 6}, {0, 0, -6}};
        DockRule.Pose over = new DockRule.Pose(DockRule.berth(100, 60, 50, -1, 0, DockRule.GAP, 0).x(), 100, 50.5, BERTH.yaw());
        DockRule.Blocked ledge = (x, y, z) -> x == 88 && y >= 70 && y <= 80;
        DockRule.Plan plan = DockRule.plan(100, 60, 50, -1, 0, hull, (x, y, z) -> false, over, ledge);
        assertTrue(plan.clear());
        assertEquals(DockRule.Approach.FROM_ABOVE, plan.approach());
        assertEquals(DockRule.GAP, plan.gap(), 1e-9);
        assertEquals(DockRule.Approach.STANDOFF, DockRule.plan(100, 60, 50, -1, 0, hull, (x, y, z) -> false, over, (x, y, z) -> false).approach());
    }

    @Test
    void whenEveryWayInIsThroughSomethingSolidThePlanIsNotClear() {
        double[][] hull = {{0, 0, 0}};
        DockRule.Pose over = new DockRule.Pose(BERTH.x(), 100, 50.5, BERTH.yaw());
        DockRule.Plan plan = DockRule.plan(100, 60, 50, -1, 0, hull, (x, y, z) -> false, over, (x, y, z) -> y == 80);
        assertFalse(plan.clear());
    }

    @Test
    void aWayInThatStartsInsideSomethingSolidIgnoresThatSolid() {
        double[][] hull = {{0, 0, 0}};
        DockRule.Pose inside = new DockRule.Pose(BERTH.x(), 100.2, 50.5, BERTH.yaw());
        assertTrue(DockRule.plan(100, 60, 50, -1, 0, hull, (x, y, z) -> false, inside, (x, y, z) -> y == 100).clear());
    }

    @Test
    void theTurnTakesTheShortWayRound() {
        DockRule.Pose from = new DockRule.Pose(0, 0, 0, Math.toRadians(170));
        DockRule.Pose to = new DockRule.Pose(0, 0, 0, Math.toRadians(-170));
        DockRule.Pose next = DockRule.ease(from, to, -1, 0, 0.5);
        assertEquals(Math.toRadians(175), next.yaw(), 1e-9);
    }

    @Test
    void aSubKnockedPastTheDriftLimitFromWhereTheHelmHoldsHerHasBrokenFree() {
        assertFalse(DockRule.brokeFree(at(3, 1, 3, 0), BERTH));
        assertTrue(DockRule.brokeFree(at(8, 3, 0, 0), BERTH));
    }
}
