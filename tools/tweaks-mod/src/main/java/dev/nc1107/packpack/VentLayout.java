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
 * except within {@link #FREE_RADIUS} of the start. The sea floor is a round chamber there (SeaFloor in the patched Lost
 * Worlds, which has the same grid, jitter and hash), at the bottom of a ravine that leads to the next site
 * (WorldLayers.ravineProfile has the arithmetic): its floor is flat at {@link #FLOOR_Y} for {@link #FLAT_RADIUS} blocks
 * round the site, so a field stands on level ground and every ore spot is at one height from its core.
 */
public final class VentLayout {
    public static final int CELL = WorldLayers.VENT_GRID;
    public static final int ORIGIN_X = WorldLayers.VENT_X;
    public static final int ORIGIN_Z = WorldLayers.VENT_Z;
    public static final int FREE_RADIUS = WorldLayers.VENT_FREE_RADIUS;
    public static final int JITTER = WorldLayers.VENT_JITTER;
    /** The y of the first water block over a chamber's bottom, 400 m down. */
    public static final int FLOOR_Y = WorldLayers.VENT_FLOOR_Y;
    public static final int FLAT_RADIUS = WorldLayers.VENT_FLAT_RADIUS;
    /** Blocks from a site's centre within which its chimneys and ore lie. */
    public static final int FIELD_RADIUS = WorldLayers.VENT_FIELD_RADIUS;
    public static final int CENTRAL_HEIGHT = WorldLayers.VENT_CENTRAL_HEIGHT;
    /** Blocks from a site where the chamber's wall ends and the plain begins. */
    public static final int RIM_RADIUS = WorldLayers.VENT_RIM_RADIUS;
    /** Blocks from a site inside which no structure starts and no sediment patch is laid: the rim and room for a structure's pieces. */
    public static final int CLEARANCE = WorldLayers.VENT_CLEARANCE;
    private static final long SALT = WorldLayers.VENT_SALT;
    private static final int MOUNDS = 14;
    private static final int SEAMS = 6;
    private static final int MAX_SMOKERS = 5;
    private static final int MAX_ORE_HEIGHT = 4;
    private static final int CLUSTER_ATTEMPTS = 120;
    private static final double SCORCH_BASE = 33.0;
    /** Fraction of the scorched floor's reach that is solid; past it the scorch thins into blobs. */
    private static final double SCORCH_SOLID = 0.8;
    /** Blocks between the lattice points of the noise that shapes the scorch's edge: its blobs are at least this wide. */
    private static final int EDGE_BLOB = 4;
    private static final double EDGE_FLOOR = 0.3;
    private static final double EDGE_SPAN = 0.45;
    private static final long EDGE_SALT = 0x5c07c4edL;
    /** Magma stays this many blocks from an ore, so its top face reads and no bubble column drags at it. */
    public static final int ORE_CLEARANCE = 2;
    /** Sulfur crusts a field has, set on the flanks of its taller chimneys. */
    public static final int CRUSTS = 14;
    private static final int CRUST_ATTEMPTS = 600;
    private static final int CRUST_MIN_LAYER = 3;
    private static final int CRUST_SPACING = 2;
    private static final long GARNIERITE_SALT = 0x6a2d1e55L;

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
        DIAMOND("gtceu:basalt_diamond_ore", 1, 3),
        /** Nickel, laid after the crusts from its own stream so adding it moved no other spot of a field made before it. */
        GARNIERITE("gtceu:basalt_garnierite_ore", 3, 3);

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

    /** What a chimney is capped with: the core, a smoking nozzle, a glowing magma vent, or nothing where it broke off. */
    public enum Top {
        CORE, SMOKER, MAGMA, BROKEN
    }

    /**
     * A spire that thins from {@code radius} at the floor to a block or two at its top, whose centre drifts by
     * ({@code tipDx}, {@code tipDz}) from the bottom to the top, so spires lean and their flanks are ragged.
     */
    public record Chimney(int dx, int dz, int height, int radius, int tipDx, int tipDz, Top top) {
        private static final double TIP_RADIUS = 0.7;

        double centreX(int layer) {
            return dx + tipDx * layer / (double) Math.max(1, height - 1);
        }

        double centreZ(int layer) {
            return dz + tipDz * layer / (double) Math.max(1, height - 1);
        }

        /** The block column the spire's nozzle or core stands in. */
        public int tipX() {
            return dx + tipDx;
        }

        public int tipZ() {
            return dz + tipDz;
        }

        boolean covers(int x, int z, int layer) {
            double thin = Math.pow(1 - layer / (double) height, 1.3);
            double reach = TIP_RADIUS + (radius - TIP_RADIUS) * thin + rough(x, z, layer);
            double ax = x - centreX(layer);
            double az = z - centreZ(layer);
            return ax * ax + az * az <= reach * reach;
        }

        private double rough(int x, int z, int layer) {
            long h = VentLayout.mix(((long) (dx * 31 + dz) << 40) ^ ((long) x << 24) ^ ((long) z << 8) ^ (layer >> 1));
            return (h >>> 40 & 255) / 255.0 * 0.7 - 0.3;
        }

        /** Blocks of rock stacked over the floor in a column: up to the highest layer of the spire that reaches it. */
        int rockHeight(int x, int z) {
            for (int layer = height - 1; layer >= 0; layer--) {
                if (covers(x, z, layer)) {
                    return layer + 1;
                }
            }
            return 0;
        }
    }

    /** A low outcrop of rock on the scorched floor. */
    public record Mound(int dx, int dz, int radius, int height) {
        int rockHeight(int x, int z) {
            double away = Math.hypot(x - dx, z - dz) / radius;
            return away >= 1 ? 0 : (int) Math.round(height * (1 - away * away));
        }
    }

    /** An ore block {@code dy} over the floor's top block, always on rock that stands over the floor. */
    public record OreSpot(int dx, int dz, int dy, Ore ore) {
    }

    /** A sulfur crust block {@code dy} over the floor's top block, in the flank of a chimney where the open water touches it. */
    public record CrustSpot(int dx, int dz, int dy) {
    }

    /** How far the scorched floor reaches in each direction, and the glowing seams that run out of the central spire. */
    public record Scorch(double base, List<Double> phases, List<Double> seams) {
        public double reach(int dx, int dz) {
            double angle = Math.atan2(dz, dx);
            return base + 3.0 * Math.cos(2 * angle + phases.get(0)) + 2.5 * Math.cos(3 * angle + phases.get(1))
                    + 1.5 * Math.cos(5 * angle + phases.get(2));
        }

        /** Whether the scorched floor covers a column: solid well past the chimneys, then in smooth blobs that thin to the edge. */
        public boolean covers(int dx, int dz) {
            double away = Math.hypot(dx, dz);
            double reach = reach(dx, dz);
            if (away > reach) {
                return false;
            }
            double solid = reach * SCORCH_SOLID;
            return away <= solid || edgeNoise(dx, dz) <= EDGE_FLOOR + EDGE_SPAN * (reach - away) / (reach - solid);
        }

        public boolean seam(int dx, int dz) {
            double away = Math.hypot(dx, dz);
            for (double angle : seams) {
                double along = dx * Math.cos(angle) + dz * Math.sin(angle);
                double across = -dx * Math.sin(angle) + dz * Math.cos(angle) - 1.5 * Math.sin(along * 0.35 + angle * 3);
                if (along >= 5 && away <= reach(dx, dz) * 0.9 && Math.abs(across) < 0.7) {
                    return true;
                }
            }
            return false;
        }
    }

    /** A field's chimneys, outcrops, scorched floor, ore spots and sulfur crusts, offsets from its site's centre. */
    public record Plan(List<Chimney> chimneys, List<Mound> mounds, Scorch scorch, List<OreSpot> ores, List<CrustSpot> crusts) {
        /** Blocks of rock over the floor's top block at an offset, whatever raises them. */
        public int rockHeight(int dx, int dz) {
            return VentLayout.rockHeight(chimneys, mounds, dx, dz);
        }

        /** Whether an ore spot lies within {@code margin} blocks of a column, on either axis. */
        public boolean nearOre(int dx, int dz, int margin) {
            return ores.stream().anyMatch(o -> Math.abs(o.dx() - dx) <= margin && Math.abs(o.dz() - dz) <= margin);
        }
    }

    private static int rockHeight(List<Chimney> chimneys, List<Mound> mounds, int dx, int dz) {
        int height = 0;
        for (Chimney chimney : chimneys) {
            height = Math.max(height, chimney.rockHeight(dx, dz));
        }
        for (Mound mound : mounds) {
            height = Math.max(height, mound.rockHeight(dx, dz));
        }
        return height;
    }

    /** Smooth value noise in 0..1, one random value every {@link #EDGE_BLOB} blocks eased between, so it has no single-block cells. */
    static double edgeNoise(int x, int z) {
        int x0 = Math.floorDiv(x, EDGE_BLOB);
        int z0 = Math.floorDiv(z, EDGE_BLOB);
        double fx = ease((x - x0 * EDGE_BLOB) / (double) EDGE_BLOB);
        double fz = ease((z - z0 * EDGE_BLOB) / (double) EDGE_BLOB);
        double near = lattice(x0, z0) + (lattice(x0 + 1, z0) - lattice(x0, z0)) * fx;
        double far = lattice(x0, z0 + 1) + (lattice(x0 + 1, z0 + 1) - lattice(x0, z0 + 1)) * fx;
        return near + (far - near) * fz;
    }

    private static double ease(double t) {
        return t * t * (3 - 2 * t);
    }

    private static double lattice(int x, int z) {
        return (mix(((long) x << 32) ^ (z & 0xffffffffL) ^ EDGE_SALT) >>> 11) / (double) (1L << 53);
    }

    static long mix(long z) {
        return WorldLayers.mix(z);
    }

    static int jitter(long cellX, long cellZ, int axis) {
        return WorldLayers.ventJitter(cellX, cellZ, axis);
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

    /** Whether a point is within {@link #CLEARANCE} blocks of a field's site or close to the rim of a ravine, which no structure may hang over. */
    public static boolean crowds(double x, double z) {
        return !near(x, z, CLEARANCE).isEmpty() || WorldLayers.nearRavine(x, z, WorldLayers.RAVINE_STRUCTURE_CLEAR);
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
        List<Chimney> chimneys = chimneys(random);
        List<Mound> mounds = mounds(random, chimneys);
        List<Double> phases = List.of(random.next(6283) / 1000.0, random.next(6283) / 1000.0, random.next(6283) / 1000.0);
        List<Double> seams = new ArrayList<>();
        for (int i = 0; i < SEAMS; i++) {
            seams.add((i + random.next(100) / 160.0) * 2 * Math.PI / SEAMS);
        }
        Scorch scorch = new Scorch(SCORCH_BASE, phases, seams);
        List<OreSpot> ores = ores(random, chimneys, mounds);
        List<CrustSpot> crusts = crusts(random, chimneys, mounds, ores);
        List<OreSpot> nickel = garnierite(new Stream(mix(site.x() * 0x9e3779b97f4a7c15L + site.z() + GARNIERITE_SALT)), chimneys, mounds, ores, crusts);
        List<OreSpot> allOres = new ArrayList<>(ores);
        allOres.addAll(nickel);
        return new Plan(List.copyOf(chimneys), List.copyOf(mounds), scorch, List.copyOf(allOres), crusts);
    }

    /** Crusts sit under the top of a tall chimney's column, on a face the water reaches, apart from each other and from the ore. */
    private static List<CrustSpot> crusts(Stream random, List<Chimney> chimneys, List<Mound> mounds, List<OreSpot> ores) {
        List<Chimney> tall = chimneys.stream().filter(c -> c.top() != Top.BROKEN && c.height() >= 8).toList();
        Set<Long> oreColumns = new HashSet<>();
        ores.forEach(o -> oreColumns.add(((long) o.dx() << 32) ^ (o.dz() & 0xffffffffL)));
        List<CrustSpot> crusts = new ArrayList<>();
        for (int attempt = 0; attempt < CRUST_ATTEMPTS && crusts.size() < CRUSTS; attempt++) {
            Chimney host = tall.get(random.next(tall.size()));
            int reach = host.radius() + 1;
            int dx = host.dx() + random.next(2 * reach + 1) - reach;
            int dz = host.dz() + random.next(2 * reach + 1) - reach;
            int dy = CRUST_MIN_LAYER + random.next(Math.max(1, host.height() - CRUST_MIN_LAYER - 1));
            CrustSpot spot = new CrustSpot(dx, dz, dy);
            if (!oreColumns.contains(((long) dx << 32) ^ (dz & 0xffffffffL)) && isFlank(chimneys, mounds, spot)
                    && crusts.stream().noneMatch(c -> crowds(c, spot))) {
                crusts.add(spot);
            }
        }
        return List.copyOf(crusts);
    }

    private static boolean crowds(CrustSpot a, CrustSpot b) {
        return Math.abs(a.dx() - b.dx()) < CRUST_SPACING && Math.abs(a.dz() - b.dz()) < CRUST_SPACING && Math.abs(a.dy() - b.dy()) < CRUST_SPACING;
    }

    /** Solid rock with a shorter column beside it, so water touches the block, and not the top block of its column. */
    private static boolean isFlank(List<Chimney> chimneys, List<Mound> mounds, CrustSpot spot) {
        if (rockHeight(chimneys, mounds, spot.dx(), spot.dz()) <= spot.dy()) {
            return false;
        }
        return rockHeight(chimneys, mounds, spot.dx() + 1, spot.dz()) < spot.dy() || rockHeight(chimneys, mounds, spot.dx() - 1, spot.dz()) < spot.dy()
                || rockHeight(chimneys, mounds, spot.dx(), spot.dz() + 1) < spot.dy() || rockHeight(chimneys, mounds, spot.dx(), spot.dz() - 1) < spot.dy();
    }

    private static List<Chimney> chimneys(Stream random) {
        List<Chimney> chimneys = new ArrayList<>();
        chimneys.add(new Chimney(0, 0, CENTRAL_HEIGHT, 5, 0, 0, Top.CORE));
        int smokers = 0;
        int companions = 2 + random.next(2);
        for (int i = 0; i < companions; i++) {
            double angle = (i + random.next(100) / 200.0) * 2 * Math.PI / companions;
            double away = 5 + random.next(4);
            chimneys.add(new Chimney(round(Math.cos(angle) * away), round(Math.sin(angle) * away), 12 + random.next(6), 3,
                    random.next(5) - 2, random.next(5) - 2, Top.SMOKER));
            smokers++;
        }
        int satellites = 4 + random.next(3);
        for (int i = 0; i < satellites; i++) {
            double angle = (i + random.next(100) / 160.0) * 2 * Math.PI / satellites;
            double away = 14 + random.next(20);
            int height = 7 + random.next(9);
            Top top = height >= 11 && smokers < MAX_SMOKERS ? Top.SMOKER : Top.MAGMA;
            smokers += top == Top.SMOKER ? 1 : 0;
            chimneys.add(new Chimney(round(Math.cos(angle) * away), round(Math.sin(angle) * away), height, 1 + random.next(2),
                    random.next(7) - 3, random.next(7) - 3, top));
        }
        int stumps = 3 + random.next(2);
        for (int i = 0; i < stumps; i++) {
            double angle = random.next(3600) / 3600.0 * 2 * Math.PI;
            double away = 8 + random.next(28);
            chimneys.add(new Chimney(round(Math.cos(angle) * away), round(Math.sin(angle) * away), 2 + random.next(2), 1 + random.next(2),
                    0, 0, Top.BROKEN));
        }
        return chimneys;
    }

    private static List<Mound> mounds(Stream random, List<Chimney> chimneys) {
        List<Mound> mounds = new ArrayList<>();
        for (int i = 0; i < MOUNDS; i++) {
            for (int attempt = 0; attempt < 20; attempt++) {
                double angle = random.next(3600) / 3600.0 * 2 * Math.PI;
                double away = 9 + random.next(FIELD_RADIUS - 12);
                Mound mound = new Mound(round(Math.cos(angle) * away), round(Math.sin(angle) * away), 3 + random.next(3), 2 + random.next(3));
                if (clearOfChimneys(mound, chimneys)) {
                    mounds.add(mound);
                    break;
                }
            }
        }
        return mounds;
    }

    private static boolean clearOfChimneys(Mound mound, List<Chimney> chimneys) {
        return chimneys.stream().noneMatch(c -> Math.hypot(mound.dx() - c.dx(), mound.dz() - c.dz()) < c.radius() + mound.radius() + 2);
    }

    /** Each cluster is a few ore blocks side by side on one outcrop or chimney foot, on its top surface so it shows. */
    private static List<OreSpot> ores(Stream random, List<Chimney> chimneys, List<Mound> mounds) {
        List<int[]> hosts = hosts(chimneys, mounds);
        List<OreSpot> ores = new ArrayList<>();
        Set<Long> taken = new HashSet<>();
        for (Ore ore : Ore.values()) {
            if (ore != Ore.GARNIERITE) {
                placeClusters(random, ore, hosts, taken, chimneys, mounds, ores);
            }
        }
        return List.copyOf(ores);
    }

    /** The nickel clusters, on columns neither another ore nor a crust holds. */
    private static List<OreSpot> garnierite(Stream random, List<Chimney> chimneys, List<Mound> mounds, List<OreSpot> ores, List<CrustSpot> crusts) {
        Set<Long> taken = new HashSet<>();
        ores.forEach(o -> taken.add(((long) o.dx() << 32) ^ (o.dz() & 0xffffffffL)));
        crusts.forEach(c -> taken.add(((long) c.dx() << 32) ^ (c.dz() & 0xffffffffL)));
        List<OreSpot> nickel = new ArrayList<>();
        placeClusters(random, Ore.GARNIERITE, hosts(chimneys, mounds), taken, chimneys, mounds, nickel);
        return nickel;
    }

    private static List<int[]> hosts(List<Chimney> chimneys, List<Mound> mounds) {
        List<int[]> hosts = new ArrayList<>();
        for (Mound mound : mounds) {
            hosts.add(new int[]{mound.dx(), mound.dz(), mound.radius()});
        }
        for (Chimney chimney : chimneys) {
            if (chimney.top() != Top.BROKEN) {
                hosts.add(new int[]{chimney.dx(), chimney.dz(), chimney.radius() + 1});
            }
        }
        return hosts;
    }

    private static void placeClusters(Stream random, Ore ore, List<int[]> hosts, Set<Long> taken, List<Chimney> chimneys, List<Mound> mounds,
            List<OreSpot> out) {
        for (int c = 0; c < ore.clusters; c++) {
            int[] centre = null;
            int placed = 0;
            for (int attempt = 0; attempt < CLUSTER_ATTEMPTS && placed < ore.perCluster; attempt++) {
                int[] host = hosts.get(random.next(hosts.size()));
                int dx = centre == null ? host[0] + random.next(2 * host[2] + 1) - host[2] : centre[0] + random.next(5) - 2;
                int dz = centre == null ? host[1] + random.next(2 * host[2] + 1) - host[2] : centre[1] + random.next(5) - 2;
                int dy = rockHeight(chimneys, mounds, dx, dz);
                if (dy >= 1 && dy <= MAX_ORE_HEIGHT && Math.hypot(dx, dz) <= FIELD_RADIUS && taken.add(((long) dx << 32) ^ (dz & 0xffffffffL))) {
                    centre = centre == null ? new int[]{dx, dz} : centre;
                    out.add(new OreSpot(dx, dz, dy, ore));
                    placed++;
                }
            }
        }
    }

    private static int round(double value) {
        return (int) Math.round(value);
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
