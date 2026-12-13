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
    /** The y of the first water block over every ravine's and chamber's floor. */
    public static final int RAVINE_FLOOR_Y = -214;
    public static final int RAVINE_GLOW_PER_MILLE = 36;
    public static final int RAVINE_GLOW_TOP_PER_MILLE = 24;
    public static final int RAVINE_GLOW_HEIGHT = 200;
    public static final int RAVINE_LICHEN_PER_MILLE = 60;
    public static final int RAVINE_CHAMBER_GLOW = 3;
    public static final int RAVINE_CHAMBER_MAGMA_PER_MILLE = 110;
    public static final int VENT_FIELD_RADIUS = 36;
    public static final int VENT_GRID = 1024;
    public static final int VENT_X = 1152;
    public static final int VENT_Z = 640;
    public static final int VENT_FREE_RADIUS = 1000;
    public static final int VENT_JITTER = 80;
    public static final long VENT_SALT = 0x7e17c0de5eedL;
    /** A vent chamber's floor is flat out to here. */
    public static final int VENT_FLAT_RADIUS = 44;
    /** A vent chamber's wall reaches the plain here. */
    public static final int VENT_RIM_RADIUS = 68;
    public static final long RAVINE_SALT = 0x5ea70d7c0ffeeL;
    public static final int RAVINE_FLOOR_HALF = 16;
    public static final int RAVINE_RIM_MIN = 30;
    public static final int RAVINE_RIM_MAX = 45;
    public static final int RAVINE_SWAY_MIN = 20;
    public static final int RAVINE_SWAY_MAX = 40;
    public static final int RAVINE_STRUCTURE_CLEAR = 96;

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

    /** Whether a cell of the vent grid has a site: none within VENT_FREE_RADIUS of the origin. */
    public static boolean hasSite(long cellX, long cellZ) {
        return Math.hypot((double) (VENT_X + VENT_GRID * cellX), (double) (VENT_Z + VENT_GRID * cellZ)) >= VENT_FREE_RADIUS;
    }

    public static int siteX(long cellX, long cellZ) {
        return (int) (VENT_X + VENT_GRID * cellX) + ventJitter(cellX, cellZ, 0);
    }

    public static int siteZ(long cellX, long cellZ) {
        return (int) (VENT_Z + VENT_GRID * cellZ) + ventJitter(cellX, cellZ, 1);
    }

    /** A hashed number in [0, 1) of a site's cell, one for each k. */
    public static double ravineUnit(long cellX, long cellZ, int k) {
        long h = mix(mix(cellX * 0x9e3779b97f4a7c15L + RAVINE_SALT) ^ (cellZ * 0xc2b2ae3d27d4eb4fL + k));
        return (h >>> 11) / (double) (1L << 53);
    }

    /** Where a site's ravine leads: 0 for nowhere, 1 to the site east of it, 2 to the one south of it. */
    public static int ravineTarget(long cellX, long cellZ) {
        if (!hasSite(cellX, cellZ)) {
            return 0;
        }
        boolean eastFirst = ravineUnit(cellX, cellZ, 0) < 0.5;
        if (eastFirst && hasSite(cellX + 1, cellZ)) {
            return 1;
        }
        if (hasSite(cellX, cellZ + 1)) {
            return 2;
        }
        return hasSite(cellX + 1, cellZ) ? 1 : 0;
    }

    /** 0 on a floor and 1 at a rim: near vertical over the floor's edge, easing out into the plain. */
    public static double ravineProfileOf(double away, double floorHalf, double rim) {
        double t = Math.min(1.0, Math.max(0.0, (away - floorHalf) / (rim - floorHalf)));
        double u = Math.sqrt(t);
        return u * u * (3 - 2 * u);
    }

    /** How far a point is from the path of a site's ravine (index 0) and the half width of its rim there (index 1), or null past either end. */
    private static double[] ravineReach(long cellX, long cellZ, double x, double z, boolean profileOnly) {
        int target = ravineTarget(cellX, cellZ);
        if (target == 0) {
            return null;
        }
        double ax = siteX(cellX, cellZ);
        double az = siteZ(cellX, cellZ);
        double dx = siteX(cellX + (target == 1 ? 1 : 0), cellZ + (target == 2 ? 1 : 0)) - ax;
        double dz = siteZ(cellX + (target == 1 ? 1 : 0), cellZ + (target == 2 ? 1 : 0)) - az;
        double length = Math.hypot(dx, dz);
        double ux = dx / length;
        double uz = dz / length;
        double qx = x - ax;
        double qz = z - az;
        double s = (qx * ux + qz * uz) / length;
        if (s < 0.0 || s > 1.0) {
            return null;
        }
        double across = -qx * uz + qz * ux;
        if (profileOnly && Math.abs(across) > RAVINE_SWAY_MAX + RAVINE_RIM_MAX) {
            return null;
        }
        double sway = RAVINE_SWAY_MIN + (RAVINE_SWAY_MAX - RAVINE_SWAY_MIN) * ravineUnit(cellX, cellZ, 1);
        double one = 2 * Math.PI * ravineUnit(cellX, cellZ, 2);
        double two = 2 * Math.PI * ravineUnit(cellX, cellZ, 3);
        double three = 2 * Math.PI * ravineUnit(cellX, cellZ, 4);
        double wave = 0.6 * Math.sin(3 * Math.PI * s + one) + 0.4 * Math.sin(7 * Math.PI * s + two);
        double slope = 0.6 * 3 * Math.PI * Math.cos(3 * Math.PI * s + one) + 0.4 * 7 * Math.PI * Math.cos(7 * Math.PI * s + two);
        double envelope = Math.sin(Math.PI * s);
        double offset = sway * envelope * wave;
        double along = sway * (Math.PI * Math.cos(Math.PI * s) * wave + envelope * slope) / length;
        double away = Math.abs(across - offset) / Math.sqrt(1 + along * along);
        double rim = RAVINE_RIM_MIN + (RAVINE_RIM_MAX - RAVINE_RIM_MIN) * (0.5 + 0.5 * Math.sin(4.6 * Math.PI * s + three));
        return new double[]{away, rim};
    }

    private static double ravineScan(double x, double z, boolean profile) {
        double best = profile ? 1.0 : Double.POSITIVE_INFINITY;
        long centreX = Math.round((x - VENT_X) / VENT_GRID);
        long centreZ = Math.round((z - VENT_Z) / VENT_GRID);
        for (long i = centreX - 1; i <= centreX + 1; i++) {
            for (long j = centreZ - 1; j <= centreZ + 1; j++) {
                if (!hasSite(i, j)) {
                    continue;
                }
                double away = Math.hypot(x - siteX(i, j), z - siteZ(i, j));
                best = Math.min(best, profile ? ravineProfileOf(away, VENT_FLAT_RADIUS, VENT_RIM_RADIUS) : away - VENT_RIM_RADIUS);
                double[] reach = ravineReach(i, j, x, z, profile);
                if (reach != null) {
                    best = Math.min(best, profile ? ravineProfileOf(reach[0], RAVINE_FLOOR_HALF, reach[1]) : reach[0] - reach[1]);
                }
            }
        }
        return best;
    }

    /** Where the floor is between the bottom of the lowest chamber or ravine over a column (0) and the plain (1). */
    public static double ravineProfile(double x, double z) {
        return ravineScan(x, z, true);
    }

    /** Blocks from a column to the nearest rim of a chamber or a ravine: negative inside one, infinite far from any. */
    public static double ravineEdgeDistance(double x, double z) {
        return ravineScan(x, z, false);
    }

    /** Whether a column is within {@code reach} blocks of the rim of a chamber or a ravine, or inside one. */
    public static boolean nearRavine(double x, double z, double reach) {
        return ravineEdgeDistance(x, z) <= reach;
    }

    private Layers() {
    }
}
