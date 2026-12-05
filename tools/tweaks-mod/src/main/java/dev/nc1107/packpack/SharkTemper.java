package dev.nc1107.packpack;

/** When a shark that is not already angry goes for a player; every rule that needs no game objects. */
public final class SharkTemper {

    /** Blocks within which a hunting shark notices a player in the water. */
    public static final double HUNT_RADIUS = 10.0;

    private static final String FRIEND_NAME = "friend";

    private SharkTemper() {
    }

    public static boolean isPrey(boolean inWater, boolean creativeOrSpectator, double distanceSqr) {
        return inWater && !creativeOrSpectator && distanceSqr <= HUNT_RADIUS * HUNT_RADIUS;
    }

    /** Hybrid Aquatic's own convention: a shark named "friend" never attacks. */
    public static boolean isFriend(String customName) {
        return FRIEND_NAME.equals(customName);
    }
}
