package dev.nc1107.packpack;

import net.minecraft.resources.ResourceLocation;

import java.util.Set;

/**
 * When a launch or a ship loading may not hurt the people aboard, as pure decisions.
 * <p>
 * Deep Seas only counts a player as dry inside a ship once it has scanned the ship's compartments, and the scan
 * for a ship it has not seen yet starts on the first tick of a block entity in the new plot and is done on a worker
 * thread, a few ticks later (more on a loaded machine). Until then a player in the cabin, which is under 200 m of
 * water as far as the world is concerned, is "in water" at depth, and Deep Seas' diver pressure kills an unsuited
 * player outright. The grace is the window in which that damage is held off for the players aboard the ship that has
 * just appeared, and nowhere else.
 */
final class LaunchGrace {
    /** Deep Seas' diver pressure: the lethal one (past 60 m over the limit) and the one that ticks. */
    static final ResourceLocation CRUSHED = ResourceLocation.parse("create_submarine:crushed");
    static final ResourceLocation PRESSURE = ResourceLocation.parse("create_submarine:pressure");
    private static final Set<ResourceLocation> DIVER_PRESSURE = Set.of(CRUSHED, PRESSURE);

    /** Longest a ship is held to be "just appeared": 5 s, far past the 0.3 s a scan takes and short of a real breach. */
    static final long MAX_AGE_TICKS = 100;
    /** Longest the launch itself waits for the scan, in ms: past that the grace carries on while the scan finishes by itself. */
    static final long PRIME_BUDGET_MS = 250;
    /** How many times a ship that would not scan in time is tried, one per tick: the second try only waits for the same scan again. */
    static final int MAX_PRIME_ATTEMPTS = 2;

    private LaunchGrace() {
    }

    static boolean isDiverPressure(ResourceLocation damageType) {
        return DIVER_PRESSURE.contains(damageType);
    }

    /**
     * Whether a hit is held off: diver pressure, on a player aboard the relic sub when it appeared at most
     * {@link #MAX_AGE_TICKS} ago, before Deep Seas has scanned it, and only while Deep Seas does not already count that
     * player as dry (a player it counts as dry who is still crushed is in a breached ship, and that is not held off).
     * Only the relic sub: a player-built ship with no hull controller is never scanned, and its crew would otherwise
     * get the whole window free of pressure every time it loads.
     */
    static boolean holdsOff(ResourceLocation damageType, boolean relicShip, boolean aboard, long ageTicks, boolean scanned,
                            boolean countedDry) {
        return isDiverPressure(damageType) && relicShip && aboard && !scanned && !countedDry && ageTicks >= 0
                && ageTicks <= MAX_AGE_TICKS;
    }

    /** Whether to try the first scan of a ship now: it has the relic helm, is not scanned yet, is young and has tries left. */
    static boolean shouldPrime(boolean relicShip, boolean scanned, long ageTicks, int attempts) {
        return relicShip && !scanned && ageTicks >= 0 && ageTicks <= MAX_AGE_TICKS && attempts < MAX_PRIME_ATTEMPTS;
    }
}
