package mcjty.lostworlds.worldgen;

/**
 * GENERATED from tools/world_layers.py by tools/regen.py (the layers step). Do not edit.
 * The sea floor's layers and the dome and vent grids, read by SeaFloor and the chunk generator patch.
 */
public final class Layers {
    /** Lost Worlds' own ground level, which getGroundLevel adds its encoded height to. */
    public static final int GROUND_BASE = -15;
    /** The y of the first water block over the plain. */
    public static final int BASE = -13;
    public static final int MIN = -56;
    public static final int MAX = 72;
    /** The y of the first water block over a basin's bottom, which is also the domes' ground level. */
    public static final int DOME_FLOOR = -43;
    public static final int SAND_DEPTH = 30;
    /** The y of the first water block over a vent hollow's bottom. */
    public static final int VENT_FLOOR = -52;
    public static final int PLAIN_FLAT_GRID = 512;
    public static final int PLAIN_FLAT_OFFSET = 128;
    public static final int DOME_FLAT = 92;
    public static final int DOME_BLEND = 126;
    public static final int SPAWN_FLAT = 45;
    public static final int SPAWN_BLEND = 90;
    public static final int SPAWN_CLEAR_CHUNKS = 10;
    public static final int DOME_GRID = 1024;
    public static final int DOME_X = 640;
    public static final int DOME_Z = 128;
    public static final int DOME_FREE_RADIUS = 500;
    public static final int BASIN_FLOOR_RADIUS = 104;
    public static final int BASIN_RIM_RADIUS = 336;
    public static final int BASIN_RELIEF_RADIUS = 432;
    public static final int TUBE_WIDTH = 16;
    public static final int VENT_GRID = 1024;
    public static final int VENT_X = 1152;
    public static final int VENT_Z = 640;
    public static final int VENT_FREE_RADIUS = 1000;
    public static final int VENT_JITTER = 80;
    public static final int VENT_FLOOR_RADIUS = 44;
    public static final int VENT_RIM_RADIUS = 130;
    public static final long VENT_SALT = 0x7e17c0de5eedL;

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

    private Layers() {
    }
}
