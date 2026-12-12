package dev.nc1107.packpack;

/**
 * GENERATED from tools/world_layers.py by tools/regen.py (the layers step). Do not edit.
 * The world's depths, ratings and vent grid, read by the tweaks mod.
 */
public final class WorldLayers {
    /** The sea surface; depth is this minus a y. */
    public static final int SEA_LEVEL = 186;
    /** The world's lowest y. */
    public static final int MIN_Y = -416;
    /** The lowest floor of the plain, under which there is only sand and bedrock. */
    public static final int SEA_FLOOR_MIN_Y = -56;
    public static final int SUIT_DEPTH_METRES = 220;
    public static final int STEEL_SUIT_DEPTH_METRES = 300;
    public static final int UNSUITED_DEPTH_METRES = 120;
    public static final int HULL_RATING_METRES = 400;
    public static final int VENT_CELL = 1024;
    public static final int VENT_ORIGIN_X = 1152;
    public static final int VENT_ORIGIN_Z = 640;
    public static final int VENT_FREE_RADIUS = 1000;
    public static final int VENT_JITTER = 80;
    /** The y of the first water block over a hollow's bottom. */
    public static final int VENT_FLOOR_Y = -52;
    public static final int VENT_FLAT_RADIUS = 44;
    public static final int VENT_FIELD_RADIUS = 36;
    public static final int VENT_CENTRAL_HEIGHT = 22;
    public static final int VENT_RIM_RADIUS = 130;
    public static final int VENT_CLEARANCE = 192;
    public static final long VENT_SALT = 0x7e17c0de5eedL;
    public static final int DOME_CLEARANCE = 380;

    public static long mix(long z) {
        z = (z ^ (z >>> 30)) * 0xbf58476d1ce4e5b9L;
        z = (z ^ (z >>> 27)) * 0x94d049bb133111ebL;
        return z ^ (z >>> 31);
    }

    /** The jitter, in -VENT_JITTER..VENT_JITTER, of a vent site's cell along one axis (0 for x, 1 for z). */
    public static int ventJitter(long cellX, long cellZ, int axis) {
        long h = mix(mix(cellX * 0x9e3779b97f4a7c15L + VENT_SALT) ^ (cellZ * 0xc2b2ae3d27d4eb4fL + axis));
        return (int) Math.floorMod(h, 2L * VENT_JITTER + 1) - VENT_JITTER;
    }

    private WorldLayers() {
    }
}
