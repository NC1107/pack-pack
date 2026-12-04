package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertTrue;

import dev.nc1107.packpack.RescueRules.Admission;
import dev.nc1107.packpack.RescueRules.Reading;
import dev.nc1107.packpack.RescueRules.Source;
import dev.nc1107.packpack.RescueRules.Step;
import dev.nc1107.packpack.RescueRules.Trigger;
import java.util.EnumSet;
import java.util.List;
import java.util.Set;
import org.junit.jupiter.api.Test;

class RescueRulesTest {
    private static final Set<Trigger> NONE = EnumSet.noneOf(Trigger.class);
    private static final int SUIT = SuitRating.DEPTH_METRES;

    private static Reading calm() {
        return new Reading(-14, -64, 200, 0, SUIT, 300, 20f, true, false, Long.MAX_VALUE, false, 0, 0);
    }

    private static Reading withAir(Reading r, int air, boolean sealed) {
        return new Reading(r.y(), r.minBuildHeight(), r.depth(), r.descentPerTick(), r.rating(), air, r.health(), sealed,
                r.submerged(), r.ticksSincePressure(), r.leaseActive(), r.leaseAgeTicks(), r.displacement());
    }

    private static Reading wet(double depth, double rate, int rating) {
        return new Reading(186 - depth, -64, depth, rate, rating, 300, 20f, false, true, Long.MAX_VALUE, false, 0, 0);
    }

    @Test
    void aPlayerInASealedCellAtTheFloorOfTheSeaHasNoTrigger() {
        assertEquals(NONE, RescueRules.evaluate(calm(), NONE));
    }

    @Test
    void theSuitRatingComesFromTheOneConstantTheMixinUses() {
        assertEquals(220, SuitRating.DEPTH_METRES);
        assertEquals(SuitRating.DEPTH_METRES, SuitRating.metres(true));
        assertEquals(SuitRating.UNSUITED_DEPTH_METRES, SuitRating.metres(false));
    }

    @Test
    void lowAirOutsideASealedCellTriggersAndInsideItDoesNot() {
        assertTrue(RescueRules.air(RescueRules.AIR_ENTER, false, false));
        assertFalse(RescueRules.air(RescueRules.AIR_ENTER + 1, false, false));
        assertFalse(RescueRules.air(0, true, false), "a sealed cell has air to breathe");
    }

    @Test
    void airLetsGoOnlyOnceItHasComeBackPastTheExitSoOneTickDoesNotFlap() {
        assertTrue(RescueRules.air(RescueRules.AIR_ENTER + 30, false, true));
        assertTrue(RescueRules.air(RescueRules.AIR_EXIT, false, true));
        assertFalse(RescueRules.air(RescueRules.AIR_EXIT + 1, false, true));
    }

    @Test
    void pressureDamageInTheLast20TicksTriggersAndHoldsUntil40() {
        assertTrue(RescueRules.pressure(0, false));
        assertTrue(RescueRules.pressure(RescueRules.PRESSURE_ENTER_TICKS, false));
        assertFalse(RescueRules.pressure(RescueRules.PRESSURE_ENTER_TICKS + 1, false));
        assertTrue(RescueRules.pressure(RescueRules.PRESSURE_ENTER_TICKS + 1, true), "hysteresis: once on it holds for longer");
        assertTrue(RescueRules.pressure(RescueRules.PRESSURE_EXIT_TICKS, true));
        assertFalse(RescueRules.pressure(RescueRules.PRESSURE_EXIT_TICKS + 1, true));
        assertFalse(RescueRules.pressure(Long.MAX_VALUE, false), "no hit yet");
        assertFalse(RescueRules.pressure(-1, false), "a clock that ran backwards is no hit");
    }

    @Test
    void aSuitedPlayerIsInDepthDangerTenMetresShortOfTheRatingAndNotBefore() {
        assertFalse(RescueRules.depth(209, 0, SUIT, false, true, false));
        assertTrue(RescueRules.depth(210, 0, SUIT, false, true, false));
        assertTrue(RescueRules.depth(235, 0, SUIT, false, true, false));
    }

    @Test
    void anUnsuitedPlayerIsHeldToTheLimitDeepSeasHasForThem() {
        int unsuited = SuitRating.metres(false);
        assertFalse(RescueRules.depth(unsuited - RescueRules.DEPTH_MARGIN - 1, 0, unsuited, false, true, false));
        assertTrue(RescueRules.depth(200, 0, unsuited, false, true, false), "at the floor of the sea, outside the hull, unsuited");
        assertFalse(RescueRules.depth(200, 0, unsuited, true, true, false), "unless a sealed cell is round them");
    }

    @Test
    void aDescentThatWouldCrossTheLineWithinTheHorizonTriggersBeforeTheLine() {
        double perTick = 0.5;
        double crossesAt = SUIT - RescueRules.DEPTH_MARGIN - perTick * RescueRules.DEPTH_HORIZON_TICKS;
        assertTrue(RescueRules.depth(crossesAt, perTick, SUIT, false, true, false));
        assertFalse(RescueRules.depth(crossesAt - 1, perTick, SUIT, false, true, false));
        assertFalse(RescueRules.depth(crossesAt, -perTick, SUIT, false, true, false), "a rise never projects past the line");
        assertFalse(RescueRules.depth(crossesAt, 0, SUIT, false, true, false));
    }

    @Test
    void aDiverDroppingOutOfTheAirlockOntoTheSeaFloorIsNotProjectedThroughIt() {
        // The third pilot run: 198.87 m and falling 0.19 a tick out of the start sub's airlock, the floor under a metre below.
        double rate = RescueRules.descentOverFloor(198.87, 0.19, 199.0);
        assertTrue(RescueRules.depth(198.87, 0.19, SUIT, false, true, false), "unclamped, the fall projects past the line");
        assertFalse(RescueRules.depth(198.87, rate, SUIT, false, true, false));
    }

    @Test
    void aFloorPastTheLineStillLetsTheDescentTrigger() {
        double rate = RescueRules.descentOverFloor(200, 0.5, 240);
        assertTrue(RescueRules.depth(200, rate, SUIT, false, true, false));
        assertEquals(0.5, RescueRules.descentOverFloor(200, 0.5, Double.POSITIVE_INFINITY));
        assertEquals(-0.2, RescueRules.descentOverFloor(200, -0.2, 201));
    }

    @Test
    void depthHoldsFiveMetresPastItsLineBeforeItLetsGo() {
        double line = SUIT - RescueRules.DEPTH_MARGIN;
        assertFalse(RescueRules.depth(line - 1, 0, SUIT, false, true, false));
        assertTrue(RescueRules.depth(line - 1, 0, SUIT, false, true, true));
        assertFalse(RescueRules.depth(line - RescueRules.DEPTH_EXIT_METRES - 0.1, 0, SUIT, false, true, true));
    }

    @Test
    void healthAtOrBelowTheThresholdTriggersAndLetsGoPastTheExit() {
        assertTrue(RescueRules.health(RescueRules.HEALTH_ENTER, false));
        assertFalse(RescueRules.health(RescueRules.HEALTH_ENTER + 0.5f, false));
        assertTrue(RescueRules.health(RescueRules.HEALTH_EXIT, true));
        assertFalse(RescueRules.health(RescueRules.HEALTH_EXIT + 0.5f, true));
    }

    @Test
    void noLeaseMeansNoStuckTriggerHoweverStillThePlayerIs() {
        assertFalse(RescueRules.stuck(false, 1000, 0, false));
        assertFalse(RescueRules.stuck(false, 1000, 0, true));
    }

    @Test
    void aLeasedPlayerWhoDidNotMoveOverTheWindowIsStuck() {
        assertTrue(RescueRules.stuck(true, RescueRules.STUCK_WINDOW_TICKS, 0.1, false));
        assertFalse(RescueRules.stuck(true, RescueRules.STUCK_WINDOW_TICKS, RescueRules.STUCK_ENTER_BLOCKS, false));
    }

    @Test
    void aLeaseTooYoungToHaveAWindowOfMovementTriggersNothing() {
        assertFalse(RescueRules.stuck(true, RescueRules.STUCK_WINDOW_TICKS - 1, 0, false));
    }

    @Test
    void aStuckPlayerIsFreeOnlyOnceTheyHaveMovedPastTheExit() {
        assertTrue(RescueRules.stuck(true, 100, RescueRules.STUCK_EXIT_BLOCKS - 0.1, true));
        assertFalse(RescueRules.stuck(true, 100, RescueRules.STUCK_EXIT_BLOCKS, true));
    }

    @Test
    void belowTheWorldIsVoid() {
        assertTrue(RescueRules.belowTheWorld(-64.1, -64));
        assertFalse(RescueRules.belowTheWorld(-64.0, -64));
    }

    @Test
    void evaluateCollectsEveryActiveTriggerAndCarriesTheHysteresisFromTheLastTick() {
        Reading r = new Reading(-70, -64, 256, 0.4, SUIT, 10, 3f, false, true, 5, true, 100, 0);
        assertEquals(EnumSet.allOf(Trigger.class), RescueRules.evaluate(r, NONE));
        Reading recovering = withAir(calm(), 100, false);
        assertEquals(NONE, RescueRules.evaluate(withAir(recovering, 130, false), EnumSet.of(Trigger.AIR)));
        assertEquals(EnumSet.of(Trigger.AIR), RescueRules.evaluate(recovering, EnumSet.of(Trigger.AIR)));
        assertEquals(NONE, RescueRules.evaluate(recovering, NONE));
    }

    @Test
    void aTriggerFiresOnlyOnTheTickItBecomesActive() {
        Set<Trigger> now = EnumSet.of(Trigger.AIR, Trigger.HEALTH);
        assertEquals(EnumSet.of(Trigger.HEALTH), RescueRules.rising(now, EnumSet.of(Trigger.AIR)));
        assertEquals(NONE, RescueRules.rising(now, now));
        assertEquals(NONE, RescueRules.rising(NONE, now));
    }

    @Test
    void theMostUrgentActiveTriggerNamesTheRescue() {
        assertEquals(Trigger.VOID, RescueRules.primary(EnumSet.allOf(Trigger.class)));
        assertEquals(Trigger.PRESSURE, RescueRules.primary(EnumSet.of(Trigger.STUCK, Trigger.PRESSURE, Trigger.AIR)));
        assertNull(RescueRules.primary(NONE));
    }

    @Test
    void aRescueIsGivenUntilTheCapAndOnlyAfterTheCooldown() {
        assertEquals(Admission.GO, RescueRules.admit(1000, Long.MIN_VALUE / 4, 0));
        assertEquals(Admission.COOLDOWN, RescueRules.admit(1050, 1000, 1));
        assertEquals(Admission.GO, RescueRules.admit(1000 + RescueRules.COOLDOWN_TICKS, 1000, 1));
        assertEquals(Admission.CAPPED, RescueRules.admit(9999, 0, RescueRules.MAX_RESCUES));
        assertEquals(Admission.GO, RescueRules.admit(9999, 0, RescueRules.MAX_RESCUES - 1));
    }

    @Test
    void theLadderWarnsFirstRefillsAirOnlyForAirAndThenReturnsAPlayerWhoIsNotSafe() {
        assertEquals(List.of(Step.WARN, Step.REFILL_AIR, Step.RETURN), RescueRules.ladder(EnumSet.of(Trigger.AIR), false));
        assertEquals(List.of(Step.WARN, Step.RETURN), RescueRules.ladder(EnumSet.of(Trigger.PRESSURE), false));
        assertEquals(List.of(Step.WARN, Step.RETURN), RescueRules.ladder(EnumSet.of(Trigger.DEPTH, Trigger.HEALTH), false));
    }

    @Test
    void aPlayerAlreadyInASealedCellIsOnlyWarnedUnlessUnderTheWorld() {
        assertEquals(List.of(Step.WARN), RescueRules.ladder(EnumSet.of(Trigger.HEALTH), true));
        assertEquals(List.of(Step.WARN, Step.RETURN), RescueRules.ladder(EnumSet.of(Trigger.VOID), true));
    }

    @Test
    void stuckOnItsOwnOnlyWarnsWhereverThePlayerIs() {
        // The fourth pilot run: wedged against the supply skiff at full health and air, pulled 60 blocks back to the sub.
        assertEquals(List.of(Step.WARN), RescueRules.ladder(EnumSet.of(Trigger.STUCK), true));
        assertEquals(List.of(Step.WARN), RescueRules.ladder(EnumSet.of(Trigger.STUCK), false));
        assertEquals(List.of(Step.WARN, Step.REFILL_AIR, Step.RETURN), RescueRules.ladder(EnumSet.of(Trigger.STUCK, Trigger.AIR), false));
    }

    @Test
    void theStartSubIsAnAnchorOnlyWhileSheHasNotLaunched() {
        assertEquals(List.of(Source.NEARBY_SHIP, Source.REMEMBERED_SHIP, Source.START_SUB), RescueRules.anchorOrder(false));
        assertEquals(List.of(Source.NEARBY_SHIP, Source.REMEMBERED_SHIP), RescueRules.anchorOrder(true));
    }

    @Test
    void anUnsuitedPlayerAtTheStartOfTheRunIsRescuedBeforeTheFirstPressureCheck() {
        Set<Trigger> active = RescueRules.evaluate(wet(200, 0, SuitRating.metres(false)), NONE);
        assertEquals(EnumSet.of(Trigger.DEPTH), active, "the depth trigger needs no damage first, which would be lethal at once");
    }

    @Test
    void aSuitedPlayerAtASafeDepthHasNoTrigger() {
        assertEquals(NONE, RescueRules.evaluate(wet(100, 0.05, SUIT), NONE));
    }

    @Test
    void aStuckWarningSaysItDidNothingAndADangerSaysWhichOne() {
        assertEquals("Watchdog: you have not moved for 2 seconds (nothing was done)", RescueRules.warning(EnumSet.of(Trigger.STUCK)));
        assertEquals("Rescue: air danger", RescueRules.warning(EnumSet.of(Trigger.AIR, Trigger.STUCK)));
    }
}
