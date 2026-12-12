package dev.nc1107.packpack;

import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Optional;
import java.util.Set;

/**
 * Where the hydrothermal vent fields are and what each holds, from arithmetic alone so the worldgen feature, the vent
 * core, the helm's readout and the checks all find the same fields without a world.
 * <p>
 * A field lies in the middle of every four domes (the dome grid shifted by half a cell), jittered a little by its cell,
 * except within {@link #FREE_RADIUS} of the start. The sea floor dips into a hollow there (SeaFloor in the patched Lost
 * Worlds, which has the same grid, jitter and hash), flat at {@link #FLOOR_Y} for {@link #FLAT_RADIUS} blocks round the
 * site, so a field stands on level ground and every ore spot is at one height from its core.
 */
public final class VentLayout {
    public static final int CELL = 1024;
    public static final int ORIGIN_X = 1152;
    public static final int ORIGIN_Z = 640;
    public static final int FREE_RADIUS = 1000;
    public static final int JITTER = 80;
    /** The y of the first water block over a hollow's bottom, 236 m down at the eyes. */
    public static final int FLOOR_Y = -52;
    public static final int FLAT_RADIUS = 44;
    /** Blocks from a site's centre within which its chimneys and ore lie. */
    public static final int FIELD_RADIUS = 36;
    public static final int CENTRAL_HEIGHT = 10;
    private static final long SALT = 0x7e17c0de5eedL;
    private static final int CLUSTERS = 14;

    private VentLayout() {
    }

    public record Site(int x, int z) {
    }

    /** What an ore spot holds: the block, its drop's place in GregTech's processing and how many clusters a field has. */
    public enum Ore {
        CASSITERITE("gtceu:basalt_cassiterite_ore", 6, 4),
        GALENA("gtceu:basalt_galena_ore", 3, 4),
        SPHALERITE("gtceu:basalt_sphalerite_ore", 2, 4),
        PYRITE("gtceu:basalt_pyrite_ore", 2, 4),
        DIAMOND("gtceu:basalt_diamond_ore", 1, 3);

        private final String block;
        private final int clusters;
        private final int perCluster;

        Ore(String block, int clusters, int perCluster) {
            this.block = block;
            this.clusters = clusters;
            this.perCluster = perCluster;
        }

        public String block() {
            return block;
        }
    }

    public record Chimney(int dx, int dz, int height, int radius) {
    }

    public record OreSpot(int dx, int dz, Ore ore) {
    }

    /** A field's chimneys and ore spots, offsets from its site's centre. */
    public record Plan(List<Chimney> chimneys, List<OreSpot> ores) {
    }

    static long mix(long z) {
        z = (z ^ (z >>> 30)) * 0xbf58476d1ce4e5b9L;
        z = (z ^ (z >>> 27)) * 0x94d049bb133111ebL;
        return z ^ (z >>> 31);
    }

    static int jitter(long cellX, long cellZ, int axis) {
        long h = mix(mix(cellX * 0x9e3779b97f4a7c15L + SALT) ^ (cellZ * 0xc2b2ae3d27d4eb4fL + axis));
        return (int) Math.floorMod(h, 2L * JITTER + 1) - JITTER;
    }

    /** The site of a cell of the grid, or empty for a cell too near the start to have one. */
    public static Optional<Site> site(long cellX, long cellZ) {
        long baseX = ORIGIN_X + (long) CELL * cellX;
        long baseZ = ORIGIN_Z + (long) CELL * cellZ;
        if (Math.hypot(baseX, baseZ) < FREE_RADIUS) {
            return Optional.empty();
        }
        return Optional.of(new Site((int) baseX + jitter(cellX, cellZ, 0), (int) baseZ + jitter(cellX, cellZ, 1)));
    }

    /** The sites whose fields could reach a point within {@code reach} blocks of it. */
    public static List<Site> near(double x, double z, double reach) {
        List<Site> found = new ArrayList<>();
        long span = (long) Math.ceil((reach + JITTER) / CELL);
        long cellX = Math.round((x - ORIGIN_X) / CELL);
        long cellZ = Math.round((z - ORIGIN_Z) / CELL);
        for (long i = cellX - span; i <= cellX + span; i++) {
            for (long j = cellZ - span; j <= cellZ + span; j++) {
                site(i, j).filter(s -> Math.hypot(s.x() - x, s.z() - z) <= reach).ifPresent(found::add);
            }
        }
        return found;
    }

    /** The field nearest a point, by looking out ring by ring over the grid. */
    public static Optional<Site> nearest(double x, double z) {
        for (int reach = CELL; reach <= 16 * CELL; reach *= 2) {
            Optional<Site> best = near(x, z, reach).stream().min(java.util.Comparator.comparingDouble(s -> Math.hypot(s.x() - x, s.z() - z)));
            if (best.isPresent()) {
                return best;
            }
        }
        return Optional.empty();
    }

    public static boolean isSite(int x, int z) {
        return near(x, z, 0).stream().anyMatch(s -> s.x() == x && s.z() == z);
    }

    /** The block y a core sits at, which is also how far over the floor's top block the central chimney stands. */
    public static int coreY() {
        return FLOOR_Y - 1 + CENTRAL_HEIGHT;
    }

    /** A field is made the same every time from its site, so each chunk of it places its own part. */
    public static Plan plan(Site site) {
        Stream random = new Stream(mix(site.x() * 0x9e3779b97f4a7c15L + site.z() + SALT));
        List<Chimney> chimneys = new ArrayList<>();
        chimneys.add(new Chimney(0, 0, CENTRAL_HEIGHT, 3));
        int satellites = 5 + random.next(3);
        for (int i = 0; i < satellites; i++) {
            double angle = (i + random.next(100) / 160.0) * 2 * Math.PI / satellites;
            double away = 11 + random.next(15);
            chimneys.add(new Chimney((int) Math.round(Math.cos(angle) * away), (int) Math.round(Math.sin(angle) * away),
                    3 + random.next(5), 1));
        }
        List<OreSpot> ores = new ArrayList<>();
        Set<Long> taken = new HashSet<>();
        for (Ore ore : Ore.values()) {
            for (int c = 0; c < ore.clusters; c++) {
                int[] centre = clusterCentre(random, chimneys);
                for (int k = 0; k < ore.perCluster; k++) {
                    int dx = centre[0] + random.next(5) - 2;
                    int dz = centre[1] + random.next(5) - 2;
                    if (Math.hypot(dx, dz) <= FIELD_RADIUS && !nearChimney(dx, dz, chimneys, 1) && taken.add(((long) dx << 32) ^ (dz & 0xffffffffL))) {
                        ores.add(new OreSpot(dx, dz, ore));
                    }
                }
            }
        }
        return new Plan(List.copyOf(chimneys), List.copyOf(ores));
    }

    private static int[] clusterCentre(Stream random, List<Chimney> chimneys) {
        while (true) {
            double angle = random.next(3600) / 3600.0 * 2 * Math.PI;
            double away = 7 + random.next(FIELD_RADIUS - 9);
            int dx = (int) Math.round(Math.cos(angle) * away);
            int dz = (int) Math.round(Math.sin(angle) * away);
            if (!nearChimney(dx, dz, chimneys, 4)) {
                return new int[]{dx, dz};
            }
        }
    }

    private static boolean nearChimney(int dx, int dz, List<Chimney> chimneys, int margin) {
        return chimneys.stream().anyMatch(c -> Math.hypot(dx - c.dx(), dz - c.dz()) <= c.radius() + margin);
    }

    /** A tiny deterministic stream, so a plan does not depend on the game's random sources. */
    private static final class Stream {
        private long state;

        Stream(long seed) {
            state = seed;
        }

        int next(int bound) {
            state += 0x9e3779b97f4a7c15L;
            return (int) Math.floorMod(mix(state), (long) bound);
        }
    }
}
