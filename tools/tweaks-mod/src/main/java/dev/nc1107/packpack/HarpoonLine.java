package dev.nc1107.packpack;

import net.minecraft.world.phys.Vec3;

/**
 * The rules of the harpoon line, apart from the entity that carries them out: how far a shot goes, what it may hook,
 * what a use of the gun does in each phase, and the step that brings a hooked fish in. Distances are blocks.
 */
final class HarpoonLine {
    /** What the bolt is doing; a use of the gun means something different in each. */
    enum Phase {
        FLYING, STUCK, HOOKED, REELING, RETRACTING
    }

    static final double RANGE = 16.0;
    /** Past this distance from the diver the line parts: an unhooked bolt is wound in, a fish is let go. */
    static final double LEASH = 24.0;
    /** Faster than anything under water moves: the bolt is not slowed by the water like an arrow. */
    static final double FLIGHT_SPEED = 2.5;
    static final double REEL_SPEED = 0.75;
    static final double RETRACT_SPEED = 3.0;
    /** Close enough to the diver's chest for the fish to count as landed. */
    static final double LANDED = 1.6;
    static final int REEL_TICKS = 80;
    /** How long a bolt that hit a block stays in it before the line winds it back without being asked. */
    static final int STUCK_TICKS = 20;
    static final int RECOIL_TICKS = 10;
    static final int SHOTS_PER_GUN = 128;
    /** The most health of anything the harpoon will hook: cod and salmon have 3, Tide's swordfish 12, the big sharks far more. */
    static final double MAX_QUARRY_HEALTH = 12.0;
    /** What the bolt does to anything too big to hook, a drowned or a shark: a trident's hit. */
    static final float STRIKE_DAMAGE = 8.0f;

    private HarpoonLine() {
    }

    static boolean huntable(boolean fish, boolean enlarged, double maxHealth) {
        return fish && !enlarged && maxHealth <= MAX_QUARRY_HEALTH;
    }

    /** A hooked fish is reeled in; anything else out on the line is wound back. */
    static Phase onUse(Phase phase) {
        return phase == Phase.HOOKED ? Phase.REELING : Phase.RETRACTING;
    }

    /** What the bolt does on meeting a living thing: hook it if it can be reeled in, else strike it and come back. */
    static Phase onHit(boolean huntable) {
        return huntable ? Phase.HOOKED : Phase.RETRACTING;
    }

    static boolean stuckTimedOut(int stuckTicks) {
        return stuckTicks >= STUCK_TICKS;
    }

    static boolean outOfRange(double travelled) {
        return travelled >= RANGE;
    }

    static boolean snapped(double distanceToDiver) {
        return distanceToDiver > LEASH;
    }

    static boolean landed(double distanceToDiver) {
        return distanceToDiver <= LANDED;
    }

    static boolean reelTimedOut(int reelTicks) {
        return reelTicks >= REEL_TICKS;
    }

    /** The motion that takes `from` toward `to` by `speed`, but never past it. */
    static Vec3 stepToward(Vec3 from, Vec3 to, double speed) {
        Vec3 gap = to.subtract(from);
        double distance = gap.length();
        return distance <= speed ? gap : gap.scale(speed / distance);
    }
}
