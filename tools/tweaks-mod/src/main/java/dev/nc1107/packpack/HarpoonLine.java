package dev.nc1107.packpack;

import net.minecraft.util.Mth;
import net.minecraft.world.phys.Vec3;

/**
 * The rules of the harpoon line, apart from the entity that carries them out: how far a shot goes, what a use of the
 * gun does in each phase, and the drag that brings a hooked creature in. Distances are blocks, speeds blocks a tick.
 */
final class HarpoonLine {
    /** What the bolt is doing. */
    enum Phase {
        FLYING, STUCK, HOOKED, RETRACTING,
        /** The bolt is fast in a block and the diver is being drawn to it, then held there. */
        REELING
    }

    static final double RANGE = 16.0;
    /** Past this distance from the diver the line parts: an unhooked bolt is wound in, a creature is let go. */
    static final double LEASH = 24.0;
    /** Faster than anything under water moves: the bolt is not slowed by the water like an arrow. */
    static final double FLIGHT_SPEED = 2.5;
    /** A small fish has no fight in it: it comes in at this speed and lands. */
    static final double REEL_SPEED = 0.75;
    /**
     * A bigger creature is dragged at this over its health, between the bounds: a dolphin (10) at 0.2, a drowned (20)
     * at 0.1, a turtle (30) at 0.067, a bull shark (40) at 0.05, a great white or a whale shark at the floor of 0.02.
     * All are slower than any of them swims, so a creature with its wits about it fights the line and can win.
     */
    static final double TUG = 2.0;
    static final double MIN_TUG = 0.02;
    static final double MAX_TUG = 0.2;
    static final double RETRACT_SPEED = 3.0;
    /** Close enough to the diver's eyes for a small fish to count as landed, and for a big one to be held there. */
    static final double LANDED = 1.6;
    /** The longest a creature stays on the line: a fight the diver has not won by then breaks it. */
    static final int LINE_TICKS = 300;
    /** How long a bolt that hit a block stays in it before the line winds it back without being asked. */
    static final int STUCK_TICKS = 40;
    /**
     * How fast a diver is drawn to a block the bolt holds: far more than the suit's boots let them swim, since the
     * boots sink a diver who is not on the floor and cannot swim up, so a diver who falls from the floating sub has no
     * other way back to her side door.
     */
    static final double PULL_SPEED = 0.4;
    /** Close enough to the block for the line to hold the diver there instead of drawing them on. */
    static final double HELD_AT = 2.0;
    /** The longest a diver is held to a block without being let go. */
    static final int REEL_TICKS = 600;
    static final int RECOIL_TICKS = 10;
    static final int SHOTS_PER_GUN = 128;
    /** The most health of a fish the harpoon lands: cod and salmon have 3, Tide's swordfish 12, the big sharks far more. */
    static final double MAX_QUARRY_HEALTH = 12.0;
    /**
     * What the barb does to whatever it hooks: two bare-fisted punches, enough to anger a shark or a drowned, far from
     * killing anything with fight in it, and short of the 3 health of the smallest fish, which must live to be landed.
     */
    static final float HOOK_DAMAGE = 2.0f;

    private HarpoonLine() {
    }

    /** A fish small enough to land in the diver's hands; anything else is only dragged. */
    static boolean huntable(boolean fish, boolean enlarged, double maxHealth) {
        return fish && !enlarged && maxHealth <= MAX_QUARRY_HEALTH;
    }

    static double dragSpeed(boolean lands, double maxHealth) {
        return lands ? REEL_SPEED : Mth.clamp(TUG / Math.max(maxHealth, 1.0), MIN_TUG, MAX_TUG);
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

    static boolean lineTimedOut(int hookedTicks) {
        return hookedTicks >= LINE_TICKS;
    }

    static boolean reelTimedOut(int reelTicks) {
        return reelTicks >= REEL_TICKS;
    }

    /**
     * The diver's motion for one tick of a reel: drawn straight to the block until they are {@link #HELD_AT} from it,
     * then free to swim in any direction but never sinking. What they were doing sideways is theirs, which is what lets
     * them swim through an open door they were drawn to, and the sinking is Create's heavy boots at work.
     */
    static Vec3 reelMotion(Vec3 current, Vec3 body, Vec3 block) {
        if (body.distanceTo(block) > HELD_AT) {
            return stepToward(body, block, PULL_SPEED);
        }
        return new Vec3(current.x, Math.max(current.y, 0.0), current.z);
    }

    /** The motion that takes `from` toward `to` by `speed`, but never past it. */
    static Vec3 stepToward(Vec3 from, Vec3 to, double speed) {
        Vec3 gap = to.subtract(from);
        double distance = gap.length();
        return distance <= speed ? gap : gap.scale(speed / distance);
    }
}
