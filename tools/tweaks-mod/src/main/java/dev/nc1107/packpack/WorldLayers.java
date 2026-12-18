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
    public static final int STEEL_SUIT_DEPTH_METRES = 450;
    public static final int UNSUITED_DEPTH_METRES = 120;
    public static final int HULL_RATING_METRES = 450;
    /** Create's airInBacktank, which the tweaks mod holds the server to. */
    public static final int BACKTANK_AIR = 600;
    public static final int BACKTANK_HALF_AIR = 300;
    /** Ticks between the points of air a hand crank gives a placed backtank. */
    public static final int BACKTANK_FILL_PERIOD_TICKS = 2;
    /** Create's crankHungerMultiplier in thousandths, which the tweaks mod holds the server to. */
    public static final int CRANK_HUNGER_PER_MILLE = 1;
    /** The y of the first water block over a chamber's floor. */
    public static final int VENT_FLOOR_Y = -214;
    public static final int VENT_FIELD_RADIUS = 36;
    public static final int VENT_CENTRAL_HEIGHT = 22;
    public static final int VENT_CLEARANCE = 192;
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
    public static final int DOME_CLEARANCE = 380;
    public static final int DOME_GRID = 1024;
    public static final int DOME_X = 640;
    public static final int DOME_Z = 128;
    public static final int DOME_FREE_RADIUS = 500;
    /** Steps the airlock's pier climbs from the street to its landing and door. */
    public static final int AIRLOCK_RISE = 5;
    /** Blocks from where the pier leaves the dome's glass out to its door. */
    public static final int AIRLOCK_PIER = 9;
    /** Blocks the pier leaves the glass to the side of the middle of the dome's chunk row. */
    public static final int AIRLOCK_LATERAL = 22;
    /** Water blocks the helm keeps between a docked sub's hull and anything solid. */
    public static final int DOCK_CLEARANCE = 2;
    /** The y of every dome's airlock door's lower block. */
    public static final int AIRLOCK_DOOR_Y = -37;
    public static final int BERTH_NEAR = -5;
    public static final int BERTH_FAR = 23;
    public static final int BERTH_AFT = -15;
    public static final int BERTH_FORE = 13;
    public static final int BERTH_BELOW = -6;
    public static final int BERTH_ABOVE = 13;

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

    private WorldLayers() {
    }
}
