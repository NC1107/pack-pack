package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import net.minecraft.resources.ResourceLocation;
import org.junit.jupiter.api.Test;

class LaunchGraceTest {
    private static final ResourceLocation DROWNING = ResourceLocation.withDefaultNamespace("drown");

    @Test
    void onlyDeepSeasDiverPressureIsHeldOff() {
        assertEquals(ResourceLocation.parse("create_submarine:crushed"), LaunchGrace.CRUSHED);
        assertEquals(ResourceLocation.parse("create_submarine:pressure"), LaunchGrace.PRESSURE);
        assertTrue(LaunchGrace.holdsOff(LaunchGrace.CRUSHED, true, true, 2, false, false));
        assertTrue(LaunchGrace.holdsOff(LaunchGrace.PRESSURE, true, true, 2, false, false));
        assertFalse(LaunchGrace.holdsOff(DROWNING, true, true, 2, false, false), "drowning is not pressure");
        assertFalse(LaunchGrace.holdsOff(ResourceLocation.parse("create_submarine:suffocation"), true, true, 2, false, false));
        assertFalse(LaunchGrace.holdsOff(ResourceLocation.withDefaultNamespace("generic_kill"), true, true, 2, false, false));
    }

    @Test
    void onlyThePeopleAboardTheNewShipAreCovered() {
        assertFalse(LaunchGrace.holdsOff(LaunchGrace.CRUSHED, true, false, 2, false, false), "a diver outside the ship is on their own");
        assertFalse(LaunchGrace.holdsOff(LaunchGrace.CRUSHED, false, true, 2, false, false), "a player-built ship gets no free window");
    }

    @Test
    void aSuitedDiverNeedsNoCoverAndAnUnsuitedOneIsOnlyCoveredUntilTheShipIsScanned() {
        assertFalse(LaunchGrace.holdsOff(LaunchGrace.CRUSHED, true, true, 2, true, false), "once Deep Seas has scanned the ship it decides");
        assertFalse(LaunchGrace.holdsOff(LaunchGrace.CRUSHED, true, true, 2, false, true), "counted dry and still crushed is a breach");
    }

    @Test
    void theCoverEndsAtFiveSecondsEvenIfTheScanNeverCame() {
        assertTrue(LaunchGrace.holdsOff(LaunchGrace.CRUSHED, true, true, 0, false, false));
        assertTrue(LaunchGrace.holdsOff(LaunchGrace.CRUSHED, true, true, LaunchGrace.MAX_AGE_TICKS, false, false));
        assertFalse(LaunchGrace.holdsOff(LaunchGrace.CRUSHED, true, true, LaunchGrace.MAX_AGE_TICKS + 1, false, false));
        assertFalse(LaunchGrace.holdsOff(LaunchGrace.CRUSHED, true, true, -1, false, false), "a clock that ran backwards covers nothing");
        assertEquals(100, LaunchGrace.MAX_AGE_TICKS);
    }

    @Test
    void onlyAYoungUnscannedShipWithTheRelicHelmIsScannedEarlyAndNotForever() {
        assertTrue(LaunchGrace.shouldPrime(true, false, 0, 0));
        assertFalse(LaunchGrace.shouldPrime(false, false, 0, 0), "another ship is left to Deep Seas");
        assertFalse(LaunchGrace.shouldPrime(true, true, 0, 0), "already scanned");
        assertFalse(LaunchGrace.shouldPrime(true, false, LaunchGrace.MAX_AGE_TICKS + 1, 0), "too old to be an arrival");
        assertTrue(LaunchGrace.shouldPrime(true, false, 3, LaunchGrace.MAX_PRIME_ATTEMPTS - 1));
        assertFalse(LaunchGrace.shouldPrime(true, false, 3, LaunchGrace.MAX_PRIME_ATTEMPTS), "a ship that will not scan is not retried every tick");
    }

    @Test
    void theLaunchNeverBlocksTheServerForLong() {
        assertTrue(LaunchGrace.PRIME_BUDGET_MS * LaunchGrace.MAX_PRIME_ATTEMPTS <= 500, "at most half a second in all");
    }
}
