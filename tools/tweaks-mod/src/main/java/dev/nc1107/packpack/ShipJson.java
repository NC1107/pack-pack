package dev.nc1107.packpack;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonNull;
import com.google.gson.JsonObject;
import com.google.gson.JsonPrimitive;

import java.util.List;

/**
 * The telemetry document, schema packpack-ship/1. One ship is one JSON object, printed on one line
 * by the command and appended as one line per sample by the recorder. Distances are in blocks,
 * speeds in blocks per second, angles in degrees, yaw rate in degrees per second in the compass
 * sense (positive turns to starboard).
 */
public final class ShipJson {
    public static final String SCHEMA = "packpack-ship/1";

    /** Everything a ship line has when it is loaded, in output order. */
    public static final List<String> KEYS = List.of(
            "schema", "tick", "uuid", "name", "loaded", "forceloaded",
            "pos", "quat", "heading", "yaw", "pitch", "roll",
            "velocity", "velocity_local", "hspeed", "vy", "yaw_rate", "angular_velocity",
            "mass", "com_local", "plot_min", "plot_max", "aabb_min", "aabb_max", "keel_min_y",
            "clearance_below", "floor_below", "clearance_at", "unloaded_below",
            "ahead_dir", "floor_max_ahead", "floor_max_ahead_dist", "bumpers", "bumper_min", "unloaded_ahead",
            "helm", "deep_seas", "contacts", "blocks");

    private ShipJson() {
    }

    /** The sea floor around the ship; the clearance fields are null when no floor was found. */
    public record Terrain(Double clearanceBelow, Integer floorBelow, double[] clearanceAt, boolean unloadedBelow,
                          double[] aheadDir, Integer floorMaxAhead, double floorMaxAheadDist,
                          List<Double> bumpers, boolean unloadedAhead) {
    }

    public record Contacts(long count, long callbacks, long terrainCallbacks, List<ContactLog.Contact> last,
                           ContactLog.Contact first) {
        public Contacts(long count, long callbacks, long terrainCallbacks, List<ContactLog.Contact> last) {
            this(count, callbacks, terrainCallbacks, last, null);
        }
    }

    public record Sample(long tick, String uuid, String name, boolean forceloaded,
                         double[] pos, double[] quat, Attitude attitude,
                         double[] velocity, double[] velocityLocal, double hspeed, double yawRate, double[] angularVelocity,
                         double mass, double[] comLocal, int[] plotMin, int[] plotMax, double[] aabbMin, double[] aabbMax,
                         double keelMinY, Terrain terrain, JsonObject helm, JsonObject deepSeas, Contacts contacts, JsonObject blocks) {
    }

    public static JsonObject toJson(Sample s) {
        JsonObject o = new JsonObject();
        o.addProperty("schema", SCHEMA);
        o.addProperty("tick", s.tick());
        o.addProperty("uuid", s.uuid());
        o.add("name", s.name() == null ? JsonNull.INSTANCE : new JsonPrimitive(s.name()));
        o.addProperty("loaded", true);
        o.addProperty("forceloaded", s.forceloaded());
        o.add("pos", array(s.pos()));
        o.add("quat", array(s.quat()));
        o.addProperty("heading", round(s.attitude().heading(), 2));
        o.addProperty("yaw", round(s.attitude().yaw(), 2));
        o.addProperty("pitch", round(s.attitude().pitch(), 2));
        o.addProperty("roll", round(s.attitude().roll(), 2));
        o.add("velocity", array(s.velocity()));
        o.add("velocity_local", array(s.velocityLocal()));
        o.addProperty("hspeed", round(s.hspeed(), 3));
        o.addProperty("vy", round(s.velocity()[1], 3));
        o.addProperty("yaw_rate", round(s.yawRate(), 3));
        o.add("angular_velocity", array(s.angularVelocity()));
        o.addProperty("mass", round(s.mass(), 3));
        o.add("com_local", array(s.comLocal()));
        o.add("plot_min", array(s.plotMin()));
        o.add("plot_max", array(s.plotMax()));
        o.add("aabb_min", array(s.aabbMin()));
        o.add("aabb_max", array(s.aabbMax()));
        o.addProperty("keel_min_y", round(s.keelMinY(), 3));
        Terrain t = s.terrain();
        o.add("clearance_below", orNull(t.clearanceBelow() == null ? null : round(t.clearanceBelow(), 3)));
        o.add("floor_below", orNull(t.floorBelow()));
        o.add("clearance_at", t.clearanceAt() == null ? JsonNull.INSTANCE : array(t.clearanceAt()));
        o.addProperty("unloaded_below", t.unloadedBelow());
        o.add("ahead_dir", array(t.aheadDir()));
        o.add("floor_max_ahead", orNull(t.floorMaxAhead()));
        o.addProperty("floor_max_ahead_dist", round(t.floorMaxAheadDist(), 2));
        JsonArray bumpers = new JsonArray();
        Double nearest = null;
        for (Double d : t.bumpers()) {
            bumpers.add(orNull(d == null ? null : round(d, 2)));
            if (d != null && (nearest == null || d < nearest)) {
                nearest = d;
            }
        }
        o.add("bumpers", bumpers);
        o.add("bumper_min", orNull(nearest == null ? null : round(nearest, 2)));
        o.addProperty("unloaded_ahead", t.unloadedAhead());
        o.add("helm", s.helm() == null ? JsonNull.INSTANCE : s.helm());
        o.add("deep_seas", s.deepSeas() == null ? JsonNull.INSTANCE : s.deepSeas());
        o.add("contacts", contacts(s.contacts()));
        o.add("blocks", s.blocks());
        return o;
    }

    /** A ship that is known but not in memory: all there is to say is that it is not loaded. */
    public static JsonObject unloaded(long tick, String uuid, boolean forceloaded) {
        JsonObject o = new JsonObject();
        o.addProperty("schema", SCHEMA);
        o.addProperty("tick", tick);
        o.addProperty("uuid", uuid);
        o.addProperty("loaded", false);
        o.addProperty("forceloaded", forceloaded);
        return o;
    }

    static JsonObject contacts(Contacts c) {
        JsonObject o = new JsonObject();
        o.addProperty("count", c.count());
        o.addProperty("callbacks", c.callbacks());
        o.addProperty("terrain_callbacks", c.terrainCallbacks());
        JsonArray last = new JsonArray();
        for (ContactLog.Contact contact : c.last()) {
            last.add(contact(contact));
        }
        o.add("last", last);
        if (c.first() != null) {
            o.add("first", contact(c.first()));
        }
        return o;
    }

    private static JsonObject contact(ContactLog.Contact contact) {
        JsonObject e = new JsonObject();
        e.addProperty("tick", contact.tick());
        e.addProperty("impact_velocity", round(contact.impactVelocity(), 3));
        e.add("pos", array(new double[]{contact.x(), contact.y(), contact.z()}));
        e.addProperty("terrain", contact.terrain());
        if (contact.cell() != null) {
            e.add("cell", array(new int[]{contact.cell().getX(), contact.cell().getY(), contact.cell().getZ()}));
            e.addProperty("block", contact.block());
        }
        if (contact.world() != null) {
            e.add("world", array(new int[]{contact.world().getX(), contact.world().getY(), contact.world().getZ()}));
            e.addProperty("world_block", contact.worldBlock());
        }
        return e;
    }

    static JsonArray array(double[] values) {
        JsonArray a = new JsonArray();
        for (double v : values) {
            a.add(round(v, 4));
        }
        return a;
    }

    static JsonArray array(int[] values) {
        JsonArray a = new JsonArray();
        for (int v : values) {
            a.add(v);
        }
        return a;
    }

    static double round(double v, int places) {
        double scale = Math.pow(10, places);
        return Math.round(v * scale) / scale;
    }

    static JsonElement orNull(Number n) {
        return n == null ? JsonNull.INSTANCE : new JsonPrimitive(n);
    }
}
