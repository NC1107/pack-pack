package dev.nc1107.packpack;

/**
 * The depths, in metres, Deep Seas' diver pressure lets a player stand in water at: what the diver pressure mixin
 * enforces for the pack's diving suit and what the agent rescue stays clear of.
 */
public final class SuitRating {
    public static final int DEPTH_METRES = 220;
    /** Deep Seas' own limit for a player without the full copper suit ({@code DiverPressure.onPlayerTick}); past it they take pressure damage. */
    public static final int UNSUITED_DEPTH_METRES = 120;

    private SuitRating() {
    }

    public static int metres(boolean suited) {
        return suited ? DEPTH_METRES : UNSUITED_DEPTH_METRES;
    }
}
