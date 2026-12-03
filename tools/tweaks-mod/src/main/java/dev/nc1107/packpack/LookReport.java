package dev.nc1107.packpack;

import com.google.gson.JsonArray;
import com.google.gson.JsonObject;
import java.util.List;
import java.util.Map;

/**
 * The one line {@code /packpack agent look} writes to the server log and returns: {@code PPLOOK} and a JSON object (parsed
 * by tools/e2e/look.py). Like the PPRESCUE lines, it is the record a test reads and not the chat.
 */
final class LookReport {
    static final String PREFIX = "PPLOOK ";
    static final String WORLD = "world";
    static final String SHIP = "ship";

    private LookReport() {
    }

    /** A ship the player stands on or in, with its pose: position, and orientation as x, y, z, w. */
    record ShipPose(String id, double[] pos, double[] quat) {
    }

    record Notable(String id, int[] at) {
    }

    static JsonObject json(long tick, String player, ShipPose ship, LookFrame.Cell feet, boolean eyeInWater, int radius,
                           List<LookGrid.Layer> layers, List<Notable> notable) {
        JsonObject json = new JsonObject();
        json.addProperty("tick", tick);
        json.addProperty("player", player);
        json.addProperty("frame", ship == null ? WORLD : SHIP);
        json.add("ship", ship == null ? null : shipJson(ship));
        json.add("feet", cell(feet.x(), feet.y(), feet.z()));
        json.addProperty("eye_in_water", eyeInWater);
        json.addProperty("radius", radius);
        JsonArray layerArray = new JsonArray();
        for (LookGrid.Layer layer : layers) {
            JsonObject entry = new JsonObject();
            entry.addProperty("dy", layer.dy());
            JsonArray rows = new JsonArray();
            layer.rows().forEach(rows::add);
            entry.add("rows", rows);
            layerArray.add(entry);
        }
        json.add("layers", layerArray);
        JsonObject legend = new JsonObject();
        for (Map.Entry<String, String> entry : LookCells.legend().entrySet()) {
            legend.addProperty(entry.getKey(), entry.getValue());
        }
        json.add("legend", legend);
        JsonArray notables = new JsonArray();
        for (Notable block : notable) {
            JsonObject entry = new JsonObject();
            entry.addProperty("id", block.id());
            entry.add("at", cell(block.at()[0], block.at()[1], block.at()[2]));
            notables.add(entry);
        }
        json.add("notable", notables);
        return json;
    }

    static String line(JsonObject json) {
        return PREFIX + json;
    }

    private static JsonObject shipJson(ShipPose ship) {
        JsonObject pose = new JsonObject();
        pose.add("pos", numbers(ship.pos()));
        pose.add("quat", numbers(ship.quat()));
        JsonObject out = new JsonObject();
        out.addProperty("id", ship.id());
        out.add("pose", pose);
        return out;
    }

    private static JsonArray numbers(double[] values) {
        JsonArray out = new JsonArray();
        for (double v : values) {
            out.add(Math.round(v * 1000.0) / 1000.0);
        }
        return out;
    }

    private static JsonArray cell(int x, int y, int z) {
        JsonArray out = new JsonArray();
        out.add(x);
        out.add(y);
        out.add(z);
        return out;
    }
}
