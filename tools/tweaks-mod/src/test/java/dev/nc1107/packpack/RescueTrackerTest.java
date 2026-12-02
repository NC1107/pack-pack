package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import dev.nc1107.packpack.RescueRules.Reading;
import dev.nc1107.packpack.RescueRules.Step;
import dev.nc1107.packpack.RescueRules.Trigger;
import dev.nc1107.packpack.RescueTracker.Decision;
import java.util.EnumSet;
import java.util.List;
import org.junit.jupiter.api.Test;

class RescueTrackerTest {
    private static final int SUIT = SuitRating.DEPTH_METRES;

    private static Reading sealedAndHurt() {
        return new Reading(-14, -64, 200, 0, SUIT, 300, 4f, true, false, Long.MAX_VALUE, false, 0, 0);
    }

    private static Reading drowning() {
        return new Reading(10, -64, 100, 0, SUIT, 10, 20f, false, true, Long.MAX_VALUE, false, 0, 0);
    }

    private static Reading calmInWater() {
        return new Reading(10, -64, 100, 0, SUIT, 300, 20f, false, true, Long.MAX_VALUE, false, 0, 0);
    }

    private static Reading pressuredWhileSealed() {
        return new Reading(-14, -64, 200, 0, SUIT, 300, 20f, true, false, 5, false, 0, 0);
    }

    private static Reading wetAt(double depth, double rate, int rating, boolean overworld, double y) {
        return new Reading(y, -64, depth, rate, rating, 300, 20f, false, overworld, Long.MAX_VALUE, false, 0, 0);
    }

    @Test
    void aTriggerThatStaysActiveInASealedCellWarnsOnceAndNeverBurnsTheCap() {
        RescueTracker tracker = new RescueTracker();
        int warns = 0;
        for (long tick = 0; tick < 1000; tick++) {
            Decision d = tracker.decide(tick, sealedAndHurt(), true);
            if (d.steps().equals(List.of(Step.WARN))) {
                warns++;
                tracker.settle(false);
            } else {
                assertTrue(d.steps().isEmpty());
            }
        }
        assertEquals(1, warns);
        assertEquals(0, tracker.rescues());
    }

    @Test
    void pressureHitsWhileSealedWarnOnTheRisingEdgeOnly() {
        RescueTracker tracker = new RescueTracker();
        assertEquals(List.of(Step.WARN), tracker.decide(0, pressuredWhileSealed(), true).steps());
        for (long tick = 1; tick < 1000; tick++) {
            assertTrue(tracker.decide(tick, pressuredWhileSealed(), true).steps().isEmpty());
        }
        assertEquals(0, tracker.rescues());
    }

    @Test
    void aTriggerThatLetsGoAndComesBackWarnsAgain() {
        RescueTracker tracker = new RescueTracker();
        assertEquals(List.of(Step.WARN), tracker.decide(0, sealedAndHurt(), true).steps());
        Reading healed = new Reading(-14, -64, 200, 0, SUIT, 300, 20f, true, false, Long.MAX_VALUE, false, 0, 0);
        assertTrue(tracker.decide(1, healed, true).steps().isEmpty());
        assertEquals(List.of(Step.WARN), tracker.decide(2, sealedAndHurt(), true).steps());
    }

    @Test
    void realRescuesHitTheCapAtExactlyFiveAndTheSixthIsRefusedAndReportedOnce() {
        RescueTracker tracker = new RescueTracker();
        long tick = 0;
        for (int i = 1; i <= RescueRules.MAX_RESCUES; i++) {
            Decision d = tracker.decide(tick, drowning(), true);
            assertEquals(List.of(Step.WARN, Step.REFILL_AIR, Step.RETURN), d.steps(), "rescue " + i);
            tracker.settle(true);
            assertEquals(i, tracker.rescues());
            tick += RescueRules.COOLDOWN_TICKS;
        }
        Decision capped = tracker.decide(tick, drowning(), true);
        assertTrue(capped.steps().isEmpty());
        assertTrue(capped.newlyCapped());
        assertFalse(tracker.decide(tick + RescueRules.COOLDOWN_TICKS, drowning(), true).newlyCapped());
    }

    @Test
    void aRealRescueWaitsOutTheCooldownBetweenTwoTries() {
        RescueTracker tracker = new RescueTracker();
        assertFalse(tracker.decide(0, drowning(), true).steps().isEmpty());
        tracker.settle(true);
        for (long tick = 1; tick < RescueRules.COOLDOWN_TICKS; tick++) {
            assertTrue(tracker.decide(tick, drowning(), true).steps().isEmpty(), "tick " + tick);
        }
        assertFalse(tracker.decide(RescueRules.COOLDOWN_TICKS, drowning(), true).steps().isEmpty());
    }

    @Test
    void aRescueWithNoAnchorToGoToDoesNotBurnTheCapButIsRateLimited() {
        Reading crushed = wetAt(200, 0, SuitRating.metres(false), true, -14);
        RescueTracker tracker = new RescueTracker();
        int tries = 0;
        for (long tick = 0; tick < 1000; tick++) {
            Decision d = tracker.decide(tick, crushed, true);
            if (!d.steps().isEmpty()) {
                assertEquals(List.of(Step.WARN, Step.RETURN), d.steps());
                tries++;
                tracker.settle(false);
            }
        }
        assertEquals(1000 / RescueRules.COOLDOWN_TICKS, tries, "one line per cooldown, not one per tick");
        assertEquals(0, tracker.rescues());
        assertFalse(tracker.decide(1000, crushed, true).newlyCapped());
    }

    @Test
    void aRefillWithNoAnchorStillCountsBecauseTheAirWasGivenBack() {
        RescueTracker tracker = new RescueTracker();
        assertTrue(tracker.decide(0, drowning(), true).steps().contains(Step.REFILL_AIR));
        tracker.settle(true);
        assertEquals(1, tracker.rescues());
    }

    @Test
    void aSealedAgentWhoLaterGetsStuckIsStillRescuedAfterManyWarns() {
        RescueTracker tracker = new RescueTracker();
        for (long tick = 0; tick < 500; tick++) {
            tracker.decide(tick, sealedAndHurt(), true);
        }
        Reading stuck = new Reading(-14, -64, 200, 0, SUIT, 300, 4f, true, false, Long.MAX_VALUE, true, 100, 0);
        Decision d = tracker.decide(500, stuck, true);
        assertEquals(List.of(Step.WARN, Step.RETURN), d.steps());
    }

    @Test
    void observeOnlyTracksTriggersAndDoesNothing() {
        RescueTracker tracker = new RescueTracker();
        Decision d = tracker.decide(0, drowning(), false);
        assertEquals(EnumSet.of(Trigger.AIR), d.rose());
        assertTrue(d.steps().isEmpty());
        assertEquals(0, tracker.rescues());
    }

    @Test
    void resetGivesTheCapBack() {
        RescueTracker tracker = new RescueTracker();
        for (int i = 0; i < RescueRules.MAX_RESCUES; i++) {
            tracker.decide(i * RescueRules.COOLDOWN_TICKS, drowning(), true);
            tracker.settle(true);
        }
        tracker.reset();
        assertEquals(0, tracker.rescues());
        assertFalse(tracker.decide(1, drowning(), true).steps().isEmpty());
    }

    @Test
    void anUnsuitedPlayerInAnAirFilledDomeOnTheFloorHasNoDepthTrigger() {
        Reading dome = new Reading(-14, -64, 199, 0, SuitRating.metres(false), 300, 20f, false, false, Long.MAX_VALUE, false, 0, 0);
        assertEquals(EnumSet.noneOf(Trigger.class), RescueRules.evaluate(dome, EnumSet.noneOf(Trigger.class)));
    }

    @Test
    void anUnsuitedPlayerInTheNetherBelowTheSeaLevelHasNoDepthTrigger() {
        Reading nether = wetAt(120, 0.5, SuitRating.metres(false), false, 60);
        assertEquals(EnumSet.noneOf(Trigger.class), RescueRules.evaluate(nether, EnumSet.noneOf(Trigger.class)));
    }

    @Test
    void anUnsuitedPlayerInWater100MetresDownDescendingFastTriggersByProjectionAndASteadyOneDoesNot() {
        int unsuited = SuitRating.metres(false);
        Reading diving = wetAt(100, 0.3, unsuited, true, 86);
        assertEquals(EnumSet.of(Trigger.DEPTH), RescueRules.evaluate(diving, EnumSet.noneOf(Trigger.class)));
        Reading steady = wetAt(100, 0.0, unsuited, true, 86);
        assertEquals(EnumSet.noneOf(Trigger.class), RescueRules.evaluate(steady, EnumSet.noneOf(Trigger.class)));
    }
}
