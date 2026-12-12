package mcjty.lostcities.worldgen.lost;

/**
 * GENERATED from tools/world_layers.py by tools/regen.py (the layers step). Do not edit.
 * The vent grid VentHollows keeps cities off.
 */
public final class Layers {
    public static final int VENT_GRID = 1024;
    public static final int VENT_X = 1152;
    public static final int VENT_Z = 640;
    public static final int VENT_FREE_RADIUS = 1000;
    public static final int VENT_JITTER = 80;
    public static final int VENT_RIM_RADIUS = 130;
    public static final int CHUNK_REACH = 12;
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
