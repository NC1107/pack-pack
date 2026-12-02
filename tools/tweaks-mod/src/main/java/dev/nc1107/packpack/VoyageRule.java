package dev.nc1107.packpack;

import net.minecraft.nbt.CompoundTag;

/**
 * When reaching a dome counts as a voyage, apart from the world so it can be tested without a game.
 *
 * A ship cannot enter a dome: the glass is solid, so a player aboard is never inside the sphere. Arriving by
 * ship therefore means being aboard within reach of the dome, and then getting inside it soon after.
 */
final class VoyageRule {
    /** The quest text quotes the window, so both numbers come from the constants file the quest builder reads. */
    static final int MARGIN_BLOCKS = HelmConstants.integer("chapter1", "voyage_margin_blocks");
    static final long WINDOW_TICKS = HelmConstants.integer("chapter1", "voyage_window_ticks");
    static final String LAST_ABOARD_NEAR = "packpack_aboard_near_dome";

    private VoyageRule() {
    }

    /** Whether a point is within the margin of the glass of a dome of this radius, given its squared distance from the centre. */
    static boolean withinReach(double distanceSquared, double radius) {
        double reach = radius + MARGIN_BLOCKS;
        return distanceSquared < reach * reach;
    }

    static void rememberAboardNear(CompoundTag persisted, long now) {
        persisted.putLong(LAST_ABOARD_NEAR, now + 1);
    }

    /** Whether the player was aboard within reach of a dome in the last {@link #WINDOW_TICKS}; stored as time + 1 so 0 is "never". */
    static boolean recentlyAboardNear(CompoundTag persisted, long now) {
        long stamped = persisted.getLong(LAST_ABOARD_NEAR);
        return stamped > 0 && now - (stamped - 1) <= WINDOW_TICKS;
    }

    static void forget(CompoundTag persisted) {
        persisted.remove(LAST_ABOARD_NEAR);
    }
}
