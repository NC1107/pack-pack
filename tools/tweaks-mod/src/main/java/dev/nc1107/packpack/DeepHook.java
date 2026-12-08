package dev.nc1107.packpack;

import net.minecraft.core.BlockPos;
import net.minecraft.tags.FluidTags;
import net.minecraft.world.entity.Entity;

/**
 * A fishing hook cast deep under water sinks and stays down. Every hook (vanilla's, which Aquaculture's bobber is, and
 * Tide's) bobs toward the top of the water it is in, so one cast on the sea floor rose until its line parted, about
 * 32 blocks up, long before a fish bit. A hook at the surface keeps bobbing there: a bite pulls it a little under, so
 * it only counts as deep with water in the two blocks over it. The bite and the catch stay the hook's own, so Tide's
 * depth fish come up at the depth the hook rests at. FishingHookMixin and TideFishingHookMixin apply it.
 */
public final class DeepHook {
    /** Blocks a tick: a weighted line, quicker than the bobbing it replaces and slow enough to watch. */
    static final double SINK_SPEED = 0.08;
    static final int WATER_OVER = 2;

    private DeepHook() {
    }

    public static boolean deep(Entity hook) {
        BlockPos at = hook.blockPosition();
        for (int up = 1; up <= WATER_OVER; up++) {
            if (!hook.level().getFluidState(at.above(up)).is(FluidTags.WATER)) {
                return false;
            }
        }
        return true;
    }

    /** The hook's vertical motion this tick, from the one its bobbing asked for: never up, and at least sinking. */
    public static double sink(double bobbing) {
        return Math.min(bobbing, -SINK_SPEED);
    }
}
