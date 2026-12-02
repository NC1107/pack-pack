package dev.nc1107.packpack;

import com.google.gson.JsonObject;

/**
 * The fair-mode command block of the agent play harness (see {@link AgentFair}) as pure decisions: which commands are
 * cancelled, and the PPFAIR line that records each one (parsed by tools/e2e/look.py).
 */
final class FairMode {
    static final String PREFIX = "PPFAIR ";

    private FairMode() {
    }

    /** Only a player carrying the agent tag is held to the rules of a player; RCON, the console and everyone else are never blocked. */
    static boolean blocks(boolean fair, boolean fromPlayer, boolean tagged) {
        return fair && fromPlayer && tagged;
    }

    static String line(long tick, String player, String command) {
        JsonObject json = new JsonObject();
        json.addProperty("tick", tick);
        json.addProperty("player", player);
        json.addProperty("command", command);
        return PREFIX + json;
    }
}
