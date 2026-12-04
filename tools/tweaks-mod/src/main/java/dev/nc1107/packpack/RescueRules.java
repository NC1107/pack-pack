package dev.nc1107.packpack;

import java.util.ArrayList;
import java.util.EnumSet;
import java.util.List;
import java.util.Locale;
import java.util.Set;

/**
 * When an agent test player is in danger and what the rescue does about it, as pure decisions (see {@link AgentRescue}).
 * <p>
 * Every trigger has an entry threshold and a looser exit threshold, so a value that sits on the line does not flap
 * between two ticks. A trigger "fires" on the tick it becomes active and stays active until its exit threshold.
 */
final class RescueRules {
    /** In the order of urgency: the first active one names a rescue. */
    enum Trigger {
        VOID, PRESSURE, DEPTH, AIR, HEALTH, STUCK;

        String id() {
            return name().toLowerCase(Locale.ROOT);
        }
    }

    enum Step {
        WARN, REFILL_AIR, RETURN
    }

    enum Admission {
        GO, COOLDOWN, CAPPED
    }

    enum Source {
        NEARBY_SHIP, REMEMBERED_SHIP, START_SUB;

        String id() {
            return name().toLowerCase(Locale.ROOT);
        }
    }

    /** Air is 300 at full; 60 is three seconds of breath, and it has to come back to 120 before the trigger lets go. */
    static final int AIR_ENTER = 60;
    static final int AIR_EXIT = 120;
    /** Diver pressure damage within this many ticks of now is under pressure, and for twice that after the last hit. */
    static final long PRESSURE_ENTER_TICKS = 20;
    static final long PRESSURE_EXIT_TICKS = 40;
    /** Metres short of the suit's rating where the depth trigger starts, and the metres it takes to let go. */
    static final int DEPTH_MARGIN = 10;
    static final int DEPTH_EXIT_METRES = 5;
    /** How far ahead a descent is projected, and the span the rate is measured over. */
    static final long DEPTH_HORIZON_TICKS = 60;
    static final long RATE_WINDOW_TICKS = 20;
    static final float HEALTH_ENTER = 6.0f;
    static final float HEALTH_EXIT = 10.0f;
    /** A leased player who moved less than the entry over the window is stuck; one who moved more than the exit is not. */
    static final long STUCK_WINDOW_TICKS = 40;
    static final double STUCK_ENTER_BLOCKS = 0.5;
    static final double STUCK_EXIT_BLOCKS = 1.5;
    /** The rescues a player gets in a run, and the ticks between two of them. */
    static final int MAX_RESCUES = 5;
    static final long COOLDOWN_TICKS = 100;
    /** Ships farther than this from the player are not candidates for the nearest sealed cell, and only this many are searched. */
    static final double NEARBY_BLOCKS = 128;
    static final int NEARBY_SHIPS = 4;

    private RescueRules() {
    }

    /** Everything the triggers read for one player on one tick. */
    record Reading(double y, int minBuildHeight, double depth, double descentPerTick, int rating, int air, float health, boolean sealed,
                   boolean submerged, long ticksSincePressure, boolean leaseActive, long leaseAgeTicks, double displacement) {
    }

    static boolean air(int air, boolean sealed, boolean wasActive) {
        return !sealed && air <= (wasActive ? AIR_EXIT : AIR_ENTER);
    }

    static boolean pressure(long ticksSinceHit, boolean wasActive) {
        return ticksSinceHit >= 0 && ticksSinceHit <= (wasActive ? PRESSURE_EXIT_TICKS : PRESSURE_ENTER_TICKS);
    }

    /**
     * Past the rating of what the player wears minus the margin, or on the way to it within the horizon. Deep Seas only
     * presses on a player in the overworld's water, and a sealed cell is dry at any depth, so only a submerged player
     * outside one is in danger by depth.
     */
    static boolean depth(double depth, double descentPerTick, int rating, boolean sealed, boolean submerged, boolean wasActive) {
        if (sealed || !submerged) {
            return false;
        }
        double line = rating - DEPTH_MARGIN - (wasActive ? DEPTH_EXIT_METRES : 0);
        return depth >= line || descentPerTick > 0 && depth + descentPerTick * DEPTH_HORIZON_TICKS >= line;
    }

    /**
     * The descent the depth trigger projects, stopped by the floor under the player: a diver dropping out of an airlock
     * onto the sea floor falls fast for a moment but can only sink as far as the ground. {@code floorDepth} is the depth of
     * the first floor below within the horizon, or infinity when there is none.
     */
    static double descentOverFloor(double depth, double descentPerTick, double floorDepth) {
        if (descentPerTick <= 0 || Double.isInfinite(floorDepth)) {
            return descentPerTick;
        }
        return Math.min(descentPerTick, Math.max(0, floorDepth - depth) / DEPTH_HORIZON_TICKS);
    }

    static boolean health(float health, boolean wasActive) {
        return health <= (wasActive ? HEALTH_EXIT : HEALTH_ENTER);
    }

    /** Stuck needs a lease that has run long enough to leave a window of movement to judge; with no lease there is no trigger. */
    static boolean stuck(boolean leaseActive, long leaseAgeTicks, double displacement, boolean wasActive) {
        return leaseActive && leaseAgeTicks >= STUCK_WINDOW_TICKS
                && displacement < (wasActive ? STUCK_EXIT_BLOCKS : STUCK_ENTER_BLOCKS);
    }

    static boolean belowTheWorld(double y, int minBuildHeight) {
        return y < minBuildHeight;
    }

    /** The triggers active on this tick, given the ones that were active on the last. */
    static Set<Trigger> evaluate(Reading r, Set<Trigger> before) {
        Set<Trigger> now = EnumSet.noneOf(Trigger.class);
        add(now, Trigger.VOID, belowTheWorld(r.y(), r.minBuildHeight()));
        add(now, Trigger.PRESSURE, pressure(r.ticksSincePressure(), before.contains(Trigger.PRESSURE)));
        add(now, Trigger.DEPTH, depth(r.depth(), r.descentPerTick(), r.rating(), r.sealed(), r.submerged(), before.contains(Trigger.DEPTH)));
        add(now, Trigger.AIR, air(r.air(), r.sealed(), before.contains(Trigger.AIR)));
        add(now, Trigger.HEALTH, health(r.health(), before.contains(Trigger.HEALTH)));
        add(now, Trigger.STUCK, stuck(r.leaseActive(), r.leaseAgeTicks(), r.displacement(), before.contains(Trigger.STUCK)));
        return now;
    }

    private static void add(Set<Trigger> into, Trigger trigger, boolean active) {
        if (active) {
            into.add(trigger);
        }
    }

    /** The triggers that became active on this tick. */
    static Set<Trigger> rising(Set<Trigger> now, Set<Trigger> before) {
        Set<Trigger> rose = EnumSet.noneOf(Trigger.class);
        rose.addAll(now);
        rose.removeAll(before);
        return rose;
    }

    /** The trigger a rescue is named for, or null when none is active. */
    static Trigger primary(Set<Trigger> active) {
        return active.stream().min(Enum::compareTo).orElse(null);
    }

    /**
     * The action bar line a rescue starts with. Stuck alone moves nobody (see {@link #ladder}), and a playtest agent read
     * "Rescue: stuck danger" as being in danger while it stood dry against a door, so that one says what it is.
     */
    static String warning(Set<Trigger> active) {
        Trigger trigger = primary(active);
        if (trigger == Trigger.STUCK) {
            return "Watchdog: you have not moved for " + STUCK_WINDOW_TICKS / 20 + " seconds (nothing was done)";
        }
        return "Rescue: " + trigger.id() + " danger";
    }

    static Admission admit(long tick, long lastRescueTick, int rescuesSoFar) {
        if (rescuesSoFar >= MAX_RESCUES) {
            return Admission.CAPPED;
        }
        return tick - lastRescueTick < COOLDOWN_TICKS ? Admission.COOLDOWN : Admission.GO;
    }

    /**
     * What a rescue does, in order: say so, give breath back when the air ran short, and take the player to an anchor.
     * A player already in a sealed cell is only moved when they are under the world, since a sealed cell is where the
     * anchor would put them anyway. Stuck on its own only warns: a player who cannot move but is in no danger is
     * something for the agent to find and report, and moving them back to the sub threw away the dive they were on.
     */
    static List<Step> ladder(Set<Trigger> active, boolean sealed) {
        List<Step> steps = new ArrayList<>(List.of(Step.WARN));
        if (active.contains(Trigger.AIR)) {
            steps.add(Step.REFILL_AIR);
        }
        boolean danger = active.stream().anyMatch(trigger -> trigger != Trigger.STUCK);
        if (active.contains(Trigger.VOID) || !sealed && danger) {
            steps.add(Step.RETURN);
        }
        return steps;
    }

    /** Where a safe anchor is looked for, best first. The start sub's spot is a candidate only until she launches: after that it is open water. */
    static List<Source> anchorOrder(boolean subLaunched) {
        return subLaunched ? List.of(Source.NEARBY_SHIP, Source.REMEMBERED_SHIP)
                : List.of(Source.NEARBY_SHIP, Source.REMEMBERED_SHIP, Source.START_SUB);
    }
}
