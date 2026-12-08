package dev.nc1107.packpack;

import java.util.Map;
import java.util.Optional;

/**
 * The start is never in a frozen ocean (Nick's call after the 0.33.0 playtest, where his sub woke under the ice of one).
 * Within {@link #RADIUS} of the world's origin, where the start sub, its escape pod and the three quest wrecks lie, a
 * frozen ocean becomes the cold ocean of the same depth class. Frozen oceans stay everywhere else, and the deep and
 * shallow classes stay as they were, so no ocean monument can take a deep ocean that was not there before.
 */
public final class StartBiome {
    /** Blocks from the origin: past the farthest quest wreck (about 140) and a minimap's view of the start. */
    public static final int RADIUS = 256;

    static final Map<String, String> THAWED = Map.of(
            "minecraft:frozen_ocean", "minecraft:cold_ocean",
            "minecraft:deep_frozen_ocean", "minecraft:deep_cold_ocean");

    private StartBiome() {
    }

    /** Whether a biome cell, in the quarter-block coordinates biome sources take, is in the start's area. */
    public static boolean near(int quartX, int quartZ) {
        long x = (long) quartX * 4 + 2;
        long z = (long) quartZ * 4 + 2;
        return x * x + z * z <= (long) RADIUS * RADIUS;
    }

    /** What a biome at the start becomes, if it is one that may not be there. */
    public static Optional<String> thawed(String biome) {
        return Optional.ofNullable(THAWED.get(biome));
    }
}
