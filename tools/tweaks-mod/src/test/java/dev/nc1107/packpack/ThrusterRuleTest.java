package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import org.junit.jupiter.api.Test;

class ThrusterRuleTest {

    @Test
    void theThrusterRunsOnASignalOrOnARepairedPoweredBatteryInReach() {
        assertTrue(ThrusterRule.runs(true, false));
        assertTrue(ThrusterRule.runs(false, true));
        assertFalse(ThrusterRule.runs(false, false));
        double inReach = 14.4 * 14.4;
        assertTrue(ThrusterRule.batteryPowers(true, true, inReach));
        assertFalse(ThrusterRule.batteryPowers(false, true, inReach), "a flat battery at noon does not run the drive");
        assertFalse(ThrusterRule.batteryPowers(true, false, inReach));
        assertFalse(ThrusterRule.batteryPowers(true, true, 17.0 * 17.0), "out of reach");
        assertTrue(ThrusterRule.batteryPowers(true, true, 16.0 * 16.0));
        assertEquals(48, RelicThruster.SPEED);
        assertEquals(16, RelicThruster.BATTERY_REACH);
        assertEquals(20, RelicThruster.BATTERY_CHECK_TICKS);
    }

    @Test
    void theFirstCheckAfterALoadAlwaysReconcilesTheSavedState() {
        // A thruster saved POWERED with neither a signal nor a battery must be stopped by its first check,
        // even though the battery's say did not change (it was false before and is false now).
        assertTrue(ThrusterRule.needsRefresh(false, false, false));
        assertTrue(ThrusterRule.needsRefresh(false, true, true));
        assertFalse(ThrusterRule.runs(false, false), "which then finds nothing to run it");
    }

    @Test
    void afterTheFirstCheckOnlyAChangeOfTheBatterysSayRefreshes() {
        assertFalse(ThrusterRule.needsRefresh(true, false, false));
        assertFalse(ThrusterRule.needsRefresh(true, true, true));
        assertTrue(ThrusterRule.needsRefresh(true, false, true));
        assertTrue(ThrusterRule.needsRefresh(true, true, false));
    }
}
