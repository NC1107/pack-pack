package dev.nc1107.packpack;

import com.google.gson.JsonObject;
import com.google.gson.JsonParser;

import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.UncheckedIOException;
import java.nio.charset.StandardCharsets;

/**
 * What decides whether a fish trap catches anything. The numbers are in packpack/fish_trap_constants.json, which the
 * quest book's text is built from too (tools/build_quests.py), so the text and the trap cannot drift apart.
 * A trap makes one attempt every {@link #ATTEMPT_TICKS} ticks, so it costs nothing in between.
 */
final class FishTrapRule {
    private static final JsonObject CONSTANTS = load();

    static final int ATTEMPT_TICKS = CONSTANTS.get("attempt_ticks").getAsInt();
    static final int UNBAITED_ONE_IN = CONSTANTS.get("unbaited_one_in").getAsInt();
    static final int BAITED_ONE_IN = CONSTANTS.get("baited_one_in").getAsInt();
    static final int CROWD_RADIUS = CONSTANTS.get("crowd_radius").getAsInt();
    static final int CATCH_SLOTS = CONSTANTS.get("catch_slots").getAsInt();
    static final int BAIT_SLOT = 0;
    static final int SLOTS = CATCH_SLOTS + 1;

    private FishTrapRule() {
    }

    private static JsonObject load() {
        try (InputStream in = FishTrapRule.class.getResourceAsStream("/packpack/fish_trap_constants.json")) {
            if (in == null) {
                throw new IllegalStateException("missing /packpack/fish_trap_constants.json");
            }
            return JsonParser.parseReader(new InputStreamReader(in, StandardCharsets.UTF_8)).getAsJsonObject();
        } catch (IOException e) {
            throw new UncheckedIOException(e);
        }
    }

    /** A trap fishes only where it holds water and water stands over it: a waterlogged block in a puddle or a dry cabin does not. */
    static boolean canFish(boolean waterlogged, boolean waterAbove) {
        return waterlogged && waterAbove;
    }

    /**
     * The chance that one attempt lands a fish. Every other trap within the crowd radius splits the water's fish with
     * this one, so a cluster of any size catches as much as one trap does and hundreds cannot be stacked.
     */
    static double chance(boolean baited, int neighbours) {
        double alone = 1.0 / (baited ? BAITED_ONE_IN : UNBAITED_ONE_IN);
        return alone / (1 + neighbours);
    }

    /** Whether an attempt catches, for a roll uniform in [0, 1). */
    static boolean catches(double chance, double roll) {
        return roll < chance;
    }

    /** Whether this trap attempts on this tick: each trap has its own phase, so the traps of a base do not all fish on the same tick. */
    static boolean attemptsAt(long gameTime, long phase, int attemptTicks) {
        return Math.floorMod(gameTime + phase, (long) attemptTicks) == 0;
    }

    /** The average minutes between fish for a trap with this chance. */
    static double meanMinutesBetweenFish(double chance, int attemptTicks) {
        return attemptTicks / chance / (20.0 * 60.0);
    }
}
