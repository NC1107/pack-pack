package dev.nc1107.packpack;

import java.util.Optional;
import net.minecraft.core.BlockPos;

/**
 * The line of the expedition log that tells where the nearest dome is. The dome's place depends on the seed, so the
 * line is worked out once the start is built and baked into the book by the datapack's {@code packpack:place_log}.
 * It names the direction with the same {@link Compass} words as the respawn messages.
 */
final class StartLog {
    /** The storage key the datapack's place_log macro reads; the datapack puts {@link #FALLBACK} there when the mod has not. */
    static final String KEY = "dome_line";
    static final String FALLBACK = "The nearest dome is a long way out.";

    private StartLog() {
    }

    /** The nearest dome's direction from the start, or the fallback when its airlock is unknown or is where the start is. */
    static String domeLine(Optional<BlockPos> airlock, double fromX, double fromZ) {
        return airlock
                .flatMap(door -> Compass.direction(fromX, fromZ, door.getX() + 0.5, door.getZ() + 0.5))
                .map(point -> "The nearest dome lies to the " + point + ", a long way out.")
                .orElse(FALLBACK);
    }
}
