package mcjty.lostworlds.worldgen;

import net.minecraft.util.Mth;
import net.minecraft.world.level.levelgen.synth.ImprovedNoise;
import net.minecraft.world.level.levelgen.XoroshiroRandomSource;

/**
 * Height of the sea floor outside Lost Cities domes: broad plates, mid ocean ridges, trenches,
 * seamounts and a little fine relief. A pure function of block x and z, so chunks never
 * disagree at their borders and structure placement can ask for it before a chunk exists.
 *
 * The floor is flat around every 512 block step offset by 128 (a superset of the dome grid) and around
 * the world origin, where players start. Every dome stands on the flat bottom of a basin (DOME_FLOOR, wider than the
 * dome), which is past what the pack's diving suit survives, and the bottom rises on all sides to the plain through a
 * long smooth slope. A walker meets the suit's limit on that slope, a long way short of the glass, so the dome is
 * reached by diving a sub in.
 * <p>
 * Between the domes lie vent hollows: a bowl a little deeper than a basin (VENT_FLOOR), flat at the bottom and rising
 * to the plain all round, one in the middle of every four domes except near the start. The tweaks mod's VentLayout
 * puts the hydrothermal vent fields in them and finds the same sites from the same arithmetic, so the two must agree.
 */
public final class SeaFloor {
    public static final int BASE = Layers.BASE;
    public static final int MIN = Layers.MIN;
    public static final int MAX = Layers.MAX;
    /** The y of the first water block over a basin's bottom, which is also the domes' ground level. */
    public static final int DOME_FLOOR = Layers.DOME_FLOOR;
    public static final int SAND_DEPTH = Layers.SAND_DEPTH;

    private static final double GRID = Layers.PLAIN_FLAT_GRID;
    private static final double GRID_OFFSET = Layers.PLAIN_FLAT_OFFSET;
    private static final double DOME_FLAT = Layers.DOME_FLAT;
    private static final double DOME_BLEND = Layers.DOME_BLEND;
    private static final double SPAWN_FLAT = Layers.SPAWN_FLAT;
    private static final double SPAWN_BLEND = Layers.SPAWN_BLEND;

    private static final double DOME_GRID = Layers.DOME_GRID;
    private static final double DOME_X = Layers.DOME_X;
    private static final double DOME_Z = Layers.DOME_Z;
    /** Lost Cities builds no dome within this many blocks of the origin (citySpawnDistance1), so no basin either. */
    private static final double DOME_FREE_RADIUS = Layers.DOME_FREE_RADIUS;
    private static final double BASIN_FLOOR_RADIUS = Layers.BASIN_FLOOR_RADIUS;
    private static final double BASIN_RIM_RADIUS = Layers.BASIN_RIM_RADIUS;
    /** Plain relief only comes back past the rim, so the slope into a basin is one smooth ramp. */
    private static final double BASIN_RELIEF_RADIUS = Layers.BASIN_RELIEF_RADIUS;

    /** The y of the first water block over a vent hollow's bottom: past the copper suit's 220 m, inside the steel suit's 300 m. */
    public static final int VENT_FLOOR = Layers.VENT_FLOOR;
    private static final double VENT_GRID = Layers.VENT_GRID;
    private static final double VENT_X = Layers.VENT_X;
    private static final double VENT_Z = Layers.VENT_Z;
    /** Blocks from the world origin within which no hollow is dug, so none lies near the start. */
    private static final double VENT_FREE_RADIUS = Layers.VENT_FREE_RADIUS;
    private static final double VENT_FLOOR_RADIUS = Layers.VENT_FLOOR_RADIUS;
    private static final double VENT_RIM_RADIUS = Layers.VENT_RIM_RADIUS;

    private static final ImprovedNoise PLATE = noise(11);
    private static final ImprovedNoise RIDGE = noise(12);
    private static final ImprovedNoise RIDGE_MASK = noise(13);
    private static final ImprovedNoise TRENCH = noise(14);
    private static final ImprovedNoise MOUNT = noise(15);
    private static final ImprovedNoise DETAIL = noise(16);
    private static final ImprovedNoise HILL = noise(19);
    private static final ImprovedNoise WARP_X = noise(17);
    private static final ImprovedNoise WARP_Z = noise(18);

    private SeaFloor() {
    }

    private static ImprovedNoise noise(long seed) {
        return new ImprovedNoise(new XoroshiroRandomSource(seed));
    }

    private static double fbm(ImprovedNoise n, double x, double z, double scale, int octaves) {
        double sum = 0;
        double total = 0;
        double amplitude = 1;
        double frequency = 1.0 / scale;
        for (int i = 0; i < octaves; i++) {
            sum += amplitude * n.noise(x * frequency, 0.37 * (i + 1), z * frequency);
            total += amplitude;
            amplitude *= 0.5;
            frequency *= 2;
        }
        return sum / total;
    }

    private static double smooth(double edge0, double edge1, double v) {
        double t = Mth.clamp((v - edge0) / (edge1 - edge0), 0.0, 1.0);
        return t * t * (3 - 2 * t);
    }

    private static double distanceToGridPoint(double x, double z) {
        double dx = Math.abs(Mth.positiveModulo(x - GRID_OFFSET + GRID / 2, GRID) - GRID / 2);
        double dz = Math.abs(Mth.positiveModulo(z - GRID_OFFSET + GRID / 2, GRID) - GRID / 2);
        return Math.sqrt(dx * dx + dz * dz);
    }

    /** Blocks to the middle of the nearest dome basin, infinite where there is no dome. */
    private static double distanceToBasin(double blockX, double blockZ) {
        double centreX = DOME_X + DOME_GRID * Math.rint((blockX - DOME_X) / DOME_GRID);
        double centreZ = DOME_Z + DOME_GRID * Math.rint((blockZ - DOME_Z) / DOME_GRID);
        if (Math.hypot(centreX, centreZ) < DOME_FREE_RADIUS) {
            return Double.POSITIVE_INFINITY;
        }
        return Math.hypot(blockX - centreX, blockZ - centreZ);
    }

    /** The floor of a dome's basin at this distance from the dome's centre: the flat bottom, then the slope up to the plain. */
    private static double basinHeight(double distance) {
        return DOME_FLOOR + (BASE - DOME_FLOOR) * smooth(BASIN_FLOOR_RADIUS, BASIN_RIM_RADIUS, distance);
    }

    /** Blocks to the middle of the nearest vent hollow within reach, infinite where none is near. */
    private static double distanceToVent(double blockX, double blockZ) {
        long cellX = Math.round((blockX - VENT_X) / VENT_GRID);
        long cellZ = Math.round((blockZ - VENT_Z) / VENT_GRID);
        double nearest = Double.POSITIVE_INFINITY;
        for (long i = cellX - 1; i <= cellX + 1; i++) {
            for (long j = cellZ - 1; j <= cellZ + 1; j++) {
                double baseX = VENT_X + VENT_GRID * i;
                double baseZ = VENT_Z + VENT_GRID * j;
                if (Math.hypot(baseX, baseZ) >= VENT_FREE_RADIUS) {
                    nearest = Math.min(nearest, Math.hypot(blockX - baseX - Layers.ventJitter(i, j, 0), blockZ - baseZ - Layers.ventJitter(i, j, 1)));
                }
            }
        }
        return nearest;
    }

    /** The y of the first water block above the sea floor at this column (the floor's top block is one below). */
    public static int height(int blockX, int blockZ) {
        int plain = plainHeight(blockX, blockZ);
        double hollow = 1.0 - smooth(VENT_FLOOR_RADIUS, VENT_RIM_RADIUS, distanceToVent(blockX, blockZ));
        return hollow <= 0.0 ? plain : (int) Math.round(plain + (VENT_FLOOR - plain) * hollow);
    }

    private static int plainHeight(int blockX, int blockZ) {
        double basinDistance = distanceToBasin(blockX, blockZ);
        double flat = smooth(DOME_FLAT, DOME_BLEND, distanceToGridPoint(blockX, blockZ))
                * smooth(SPAWN_FLAT, SPAWN_BLEND, Math.sqrt((double) blockX * blockX + (double) blockZ * blockZ))
                * smooth(BASIN_RIM_RADIUS, BASIN_RELIEF_RADIUS, basinDistance);
        if (flat <= 0.0) {
            return (int) Math.round(Double.isInfinite(basinDistance) ? BASE : basinHeight(basinDistance));
        }
        double x = blockX + 140 * fbm(WARP_X, blockX, blockZ, 600, 2);
        double z = blockZ + 140 * fbm(WARP_Z, blockX, blockZ, 600, 2);

        double relief = fbm(PLATE, x, z, 1500, 3) * 20;

        double ridge = Mth.clamp(1 - Math.abs(fbm(RIDGE, x, z, 700, 3)) * 5, 0, 1);
        relief += ridge * ridge * 48 * smooth(-0.1, 0.3, fbm(RIDGE_MASK, x, z, 2200, 2));

        double trench = Mth.clamp(1 - Math.abs(fbm(TRENCH, x, z, 900, 2)) * 9, 0, 1);
        relief -= trench * trench * 40;

        double mount = fbm(MOUNT, x, z, 280, 2);
        relief += Math.max(0, mount - 0.3) / 0.7 * 60;

        relief += fbm(HILL, x, z, 130, 3) * 10;
        relief += fbm(DETAIL, x, z, 32, 2) * 3;

        return Mth.clamp((int) Math.round(BASE + relief * flat), MIN, MAX);
    }
}
