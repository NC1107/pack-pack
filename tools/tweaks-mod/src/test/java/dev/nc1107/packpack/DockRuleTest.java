package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import org.junit.jupiter.api.Test;

class DockRuleTest {
    private static final DockRule.Pose BERTH = DockRule.berth(100, 60, 50, -1, 0, 0);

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
            DockRule.Pose berth = DockRule.berth(0, 0, 0, out[0], out[1], 0);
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
        assertEquals(DockRule.Phase.FAR, DockRule.phase(at(40, 0, 0, 0), BERTH, 0, true, false, false));
    }

    @Test
    void dockOnInRangeAndSlowStartsEasingAndDockOffOnlyShowsAlignment() {
        assertEquals(DockRule.Phase.EASING, DockRule.phase(at(20, 0, 5, 1.0), BERTH, 1.0, true, false, false));
        assertEquals(DockRule.Phase.CLOSING, DockRule.phase(at(20, 0, 5, 1.0), BERTH, 1.0, false, false, false));
        assertEquals(DockRule.Phase.ALIGNED, DockRule.phase(at(1, 0, 0, 0), BERTH, 1.0, false, false, false));
    }

    @Test
    void aSubGoingTooFastIsNotTakenHoldOf() {
        assertEquals(DockRule.Phase.CLOSING, DockRule.phase(at(10, 0, 0, 0), BERTH, 6.0, true, false, false));
    }

    @Test
    void heldAndArrivedIsLockedAndLettingGoOfDockReleases() {
        assertEquals(DockRule.Phase.LOCKED, DockRule.phase(BERTH, BERTH, 0, true, true, true));
        assertEquals(DockRule.Phase.EASING, DockRule.phase(at(3, 0, 0, 0), BERTH, 0, true, true, false));
        assertEquals(DockRule.Phase.ALIGNED, DockRule.phase(BERTH, BERTH, 0, false, true, true));
        assertTrue(DockRule.Phase.LOCKED.holding());
        assertFalse(DockRule.Phase.ALIGNED.holding());
    }

    @Test
    void theApproachMovesNoFasterThanTheEaseSpeedAndArrivesExactly() {
        DockRule.Pose pose = at(20, 3, -5, 1.2);
        double travelled = 0;
        int steps = 0;
        while (!DockRule.arrived(pose, BERTH) && steps < 10_000) {
            DockRule.Pose next = DockRule.ease(pose, BERTH, 0.05);
            travelled += Math.sqrt(Math.pow(next.x() - pose.x(), 2) + Math.pow(next.y() - pose.y(), 2) + Math.pow(next.z() - pose.z(), 2));
            assertTrue(Math.sqrt(Math.pow(next.x() - pose.x(), 2) + Math.pow(next.y() - pose.y(), 2) + Math.pow(next.z() - pose.z(), 2))
                    <= DockRule.EASE_SPEED * 0.05 + 1e-9);
            pose = next;
            steps++;
        }
        assertTrue(DockRule.arrived(pose, BERTH));
        assertEquals(Math.sqrt(400 + 9 + 25), travelled, 1e-6);
    }

    @Test
    void theTurnTakesTheShortWayRound() {
        DockRule.Pose from = new DockRule.Pose(0, 0, 0, Math.toRadians(170));
        DockRule.Pose to = new DockRule.Pose(0, 0, 0, Math.toRadians(-170));
        DockRule.Pose next = DockRule.ease(from, to, 0.5);
        assertEquals(Math.toRadians(175), next.yaw(), 1e-9);
    }

    @Test
    void aSubKnockedPastTheDriftLimitFromWhereTheHelmHoldsHerHasBrokenFree() {
        assertFalse(DockRule.brokeFree(at(3, 1, 3, 0), BERTH));
        assertTrue(DockRule.brokeFree(at(8, 3, 0, 0), BERTH));
    }

    @Test
    void theBerthIsRaisedOnlyAsFarAsTheKeelNeedsAndNeverPastTheLimit() {
        assertEquals(0.0, DockRule.lift(50.0, 60.5, 4.5), 1e-9);
        assertEquals(3.0, DockRule.lift(58.0, 60.5, 4.5), 1e-9);
        assertEquals(DockRule.LIFT_MAX, DockRule.lift(80.0, 60.5, 4.5), 1e-9);
    }
}
