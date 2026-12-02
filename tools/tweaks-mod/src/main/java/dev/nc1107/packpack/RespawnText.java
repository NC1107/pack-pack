package dev.nc1107.packpack;

import java.util.Optional;

/** What a player is told when they come to after a death in the sea, worded for what really happened. */
final class RespawnText {
    private RespawnText() {
    }

    /**
     * What happened, in the player's terms. After the launch the start's spot is open water because the sub left it,
     * not because she flooded, so the message says that and where she is now.
     */
    static String pod(boolean ownSpawn, Optional<LaunchedSub.Launched> launched, double fromX, double fromZ) {
        if (launched.isEmpty()) {
            return ownSpawn ? "Your bed is under water. You came to in the escape pod beside your sub."
                    : "Your sub is flooded. You came to in the escape pod beside it.";
        }
        String cause = ownSpawn ? "Your bed is under water." : "Your sub launched and left this spot.";
        return cause + " You came to in the escape pod. " + subLine(launched.get(), fromX, fromZ);
    }

    static String dome(boolean ownSpawn, Optional<LaunchedSub.Launched> launched, double fromX, double fromZ) {
        String pulled = "Someone pulled you out of the water and brought you to a dome.";
        if (launched.isEmpty()) {
            return ownSpawn ? "Your bed is under water. Someone pulled you out and brought you to a dome."
                    : "Your sub is gone. " + pulled;
        }
        return (ownSpawn ? "Your bed is under water. " : "") + pulled + " " + subLine(launched.get(), fromX, fromZ);
    }

    /** Where the launched sub is from a point, or that nobody can say. */
    static String subLine(LaunchedSub.Launched sub, double fromX, double fromZ) {
        if (sub.position().isEmpty()) {
            return "You cannot tell where your sub is.";
        }
        String where = Compass.describe(fromX, fromZ, sub.position().get().x, sub.position().get().z);
        return sub.live() ? "Your sub is " + where + "." : "Your sub was last seen " + where + ".";
    }
}
