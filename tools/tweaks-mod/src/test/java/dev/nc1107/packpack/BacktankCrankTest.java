package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

import org.junit.jupiter.api.Test;

class BacktankCrankTest {

    @Test
    void aFullTankTakesSixtySecondsOfCranking() {
        int ticks = BacktankCrank.ticksToFill(WorldLayers.BACKTANK_AIR, WorldLayers.BACKTANK_FILL_PERIOD_TICKS);
        assertEquals(60 * 20, ticks);
    }

    @Test
    void theMixinWaitIsOneTickShorterThanThePeriodBecauseCreateGivesAirTheTickAfterTheTimerHitsZero() {
        assertEquals(1, BacktankCrank.LONGEST_WAIT_TICKS);
        assertEquals(WorldLayers.BACKTANK_FILL_PERIOD_TICKS, BacktankCrank.LONGEST_WAIT_TICKS + 1);
    }

    @Test
    void aFullFillCostsBetweenTwoAndFourHungerPoints() {
        double exhaustion = BacktankCrank.exhaustionToFill(WorldLayers.BACKTANK_AIR,
                WorldLayers.BACKTANK_FILL_PERIOD_TICKS, BacktankCrank.HUNGER_MULTIPLIER);
        double points = exhaustion / BacktankCrank.EXHAUSTION_PER_HUNGER_POINT;
        assertTrue(points >= 2 && points <= 4, "hunger points per full tank: " + points);
    }

    @Test
    void createsDefaultMultiplierWouldHaveCostMoreThanAFullBarOfFood() {
        double exhaustion = BacktankCrank.exhaustionToFill(WorldLayers.BACKTANK_AIR,
                WorldLayers.BACKTANK_FILL_PERIOD_TICKS, 0.01);
        assertTrue(exhaustion / BacktankCrank.EXHAUSTION_PER_HUNGER_POINT > 20);
    }
}
