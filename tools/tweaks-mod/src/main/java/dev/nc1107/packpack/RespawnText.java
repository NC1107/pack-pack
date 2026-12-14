package dev.nc1107.packpack;

import java.util.Optional;

/** What a player is told when they come to after a death in the sea, worded for what really happened. */
final class RespawnText {
    private static final String WOKE = "You came to on the sea floor at the crash scar, in a fresh diving suit with a half-full backtank in your pack.";

    static final String KEYCARD = " The council keycard and the bearing to the first dome's airlock are in your pack.";

    private RespawnText() {
    }

    /**
     * What happened, in the player's terms. After the launch the start's spot is open water because the sub left it,
     * not because she flooded, so the message says that and where she is now.
     */
    static String wake(boolean ownSpawn, Optional<LaunchedSub.Launched> launched, double fromX, double fromZ, double startX, double startZ) {
        String cause = ownSpawn ? "Your bed is under water." : launched.isEmpty() ? "Your sub is flooded." : "Your sub launched and left this spot.";
        return cause + " " + WOKE + " " + subWhere(launched, fromX, fromZ, startX, startZ);
    }

    /** What a player who joins after the launch is told when the sub cannot take them in: they did not launch with her, and where she went. */
    static String arrival(Optional<LaunchedSub.Launched> launched, double fromX, double fromZ) {
        String where = launched.map(sub -> " " + subLine(sub, fromX, fromZ)).orElse("");
        return "The sub has already launched. " + WOKE + where + KEYCARD;
    }

    /** What a player who joins after the launch is told when the cabin takes them in. */
    static String arrivalInCabin() {
        return "The sub has already launched. You came to in her cabin, with a diving suit and a half-full backtank." + KEYCARD;
    }

    private static String subWhere(Optional<LaunchedSub.Launched> launched, double fromX, double fromZ, double startX, double startZ) {
        return launched.map(sub -> subLine(sub, fromX, fromZ)).orElseGet(() -> "Your sub is " + Compass.describe(fromX, fromZ, startX, startZ) + ".");
    }

    /** The sub took the player in, so there is nothing to explain beyond why they were moved. */
    static String sub(boolean ownSpawn) {
        return (ownSpawn ? "Your bed is under water. " : "") + "You came to in your sub.";
    }

    static String dome(boolean ownSpawn, Optional<LaunchedSub.Launched> launched, double fromX, double fromZ) {
        String pulled = "Someone pulled you out of the water and brought you to a dome.";
        String body = launched.isEmpty()
                ? ownSpawn ? "Your bed is under water. Someone pulled you out and brought you to a dome." : "Your sub is gone. " + pulled
                : (ownSpawn ? "Your bed is under water. " : "") + pulled + " " + subLine(launched.get(), fromX, fromZ);
        return body + " The pressure outside will spare you for a minute.";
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
