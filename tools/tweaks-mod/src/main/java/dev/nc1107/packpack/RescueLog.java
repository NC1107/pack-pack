package dev.nc1107.packpack;

import com.google.gson.JsonArray;
import com.google.gson.JsonObject;

/**
 * The one line the agent rescue writes to the server log for every trigger and action: {@code PPRESCUE} and a JSON object
 * (parsed by tools/e2e/rescue.py). Like the PPCREW lines, it is the record a test reads and not the chat.
 */
final class RescueLog {
    static final String PREFIX = "PPRESCUE ";
    static final String NONE = "none";

    private RescueLog() {
    }

    /** What the line says; a null position, ship or anchor is written as none. */
    record Entry(long tick, String player, String mode, String trigger, String action, double[] pos, double depth, int air,
                 float health, boolean sealed, String vehicle, String ship, String anchor, String anchorShip, double[] dest,
                 String detail) {
    }

    static String line(Entry e) {
        JsonObject json = new JsonObject();
        json.addProperty("tick", e.tick());
        json.addProperty("player", e.player());
        json.addProperty("mode", e.mode());
        json.addProperty("trigger", e.trigger());
        json.addProperty("action", e.action());
        json.add("pos", point(e.pos()));
        json.addProperty("depth", round(e.depth()));
        json.addProperty("air", e.air());
        json.addProperty("health", round(e.health()));
        json.addProperty("sealed", e.sealed());
        json.addProperty("vehicle", orNone(e.vehicle()));
        json.addProperty("ship", orNone(e.ship()));
        json.addProperty("anchor", orNone(e.anchor()));
        json.addProperty("anchor_ship", orNone(e.anchorShip()));
        json.add("dest", point(e.dest()));
        json.addProperty("detail", e.detail() == null ? "" : e.detail());
        return PREFIX + json;
    }

    private static JsonArray point(double[] xyz) {
        JsonArray out = new JsonArray();
        if (xyz != null) {
            for (double v : xyz) {
                out.add(round(v));
            }
        }
        return out;
    }

    private static double round(double v) {
        return Math.round(v * 1000.0) / 1000.0;
    }

    private static String orNone(String text) {
        return text == null || text.isEmpty() ? NONE : text;
    }
}
