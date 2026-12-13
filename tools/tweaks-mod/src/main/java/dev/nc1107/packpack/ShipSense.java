package dev.nc1107.packpack;

import com.google.gson.JsonArray;
import com.google.gson.JsonObject;
import com.simibubi.create.content.kinetics.base.KineticBlockEntity;
import dev.ryanhcode.sable.api.physics.handle.RigidBodyHandle;
import dev.ryanhcode.sable.api.sublevel.ServerSubLevelContainer;
import dev.ryanhcode.sable.api.sublevel.SubLevelContainer;
import dev.ryanhcode.sable.companion.math.BoundingBox3ic;
import dev.ryanhcode.sable.companion.math.Pose3d;
import dev.ryanhcode.sable.sublevel.ServerSubLevel;
import net.minecraft.core.BlockPos;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.nbt.CompoundTag;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.level.block.LeverBlock;
import net.minecraft.world.level.block.entity.BlockEntity;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.block.state.properties.Property;
import net.minecraft.world.phys.Vec3;
import org.joml.Quaterniondc;
import org.joml.Vector3d;

import java.util.ArrayList;
import java.util.Comparator;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.TreeMap;
import java.util.UUID;

/**
 * Reads a Sable ship's state for the telemetry: pose, motion, mass, hull bounds, the floor below
 * and ahead, and a few named blocks. It only reads, and only from the server thread. Everything
 * the ship's hull needs a block scan for is kept for {@link #REFRESH_TICKS}.
 */
public final class ShipSense {
    /** The plot axis the ship's bow points along: the drive shaft runs along x with the screw on the low side. */
    static final Vector3d LOCAL_FORWARD = new Vector3d(1, 0, 0);
    static final int REFRESH_TICKS = 100;
    private static final int FORGET_TICKS = 20 * REFRESH_TICKS;
    /** Below this horizontal speed the way the drive pushes the ship, not its drift, says what is ahead. */
    private static final double HEADING_SPEED = 0.3;
    private static final int LAST_CONTACTS = 8;
    /** The sea surface: a scan that starts inside a wall climbs it no higher than this, because nothing above is ground. */
    private static final int SEA_TOP = (int) HelmConstants.number("depth", "surface_y");
    private static final HelmLaws.Governor GOVERNOR = HelmLaws.Governor.load();
    /** How far over the top of the hull a floor scan starts in a ravine: room for the swell of the sea floor, not for a bridge over it. */
    private static final int RAVINE_OVERHEAD = 12;
    private static final int CEILING_Y = (int) HelmConstants.number("depth", "ceiling_y");
    private static final String PLATING_GLASS = "packpack_tweaks:relic_glass";
    private static final String PLATING_HULL = "packpack_tweaks:relic_hull";

    private static final Map<UUID, Hull> HULLS = new HashMap<>();
    private static final Map<ServerLevel, TerrainProbe> PROBES = new HashMap<>();

    /** What a block scan of the ship found, reused until it is stale. */
    private record Hull(long tick, int[] plotMin, int[] plotMax, List<int[]> bottomCells, List<BlockPos> blockEntities,
                        List<BlockPos> levers, BlockPos helm) {
    }

    /**
     * The window the governor reads, one for the governor and for the telemetry: the distances ahead of the leading end
     * at which the floor is read, and how far the bumper rays reach. Both are sized for cruise, so neither depends on
     * the speed the ship holds, and the harness sees what the governor sees.
     */
    record Window(double[] distances, double reach) {
        static Window of(HelmLaws.Governor gov) {
            int steps = (int) Math.floor(gov.lookahead() / gov.step() + 1e-9);
            double[] distances = new double[steps];
            for (int i = 0; i < steps; i++) {
                distances[i] = (i + 1) * gov.step();
            }
            return new Window(distances, gov.bumperReach() + 1);
        }

        double look() {
            return distances.length == 0 ? 0 : distances[distances.length - 1];
        }
    }

    private ShipSense() {
    }

    static void forget() {
        HULLS.clear();
        PROBES.clear();
    }

    /** The loaded ships to report on: the nearest to a point, all of them, or one by id. */
    public static List<ServerSubLevel> select(ServerLevel level, Vec3 from, String who) {
        ServerSubLevelContainer container = SubLevelContainer.getContainer(level);
        if (container == null) {
            return List.of();
        }
        List<ServerSubLevel> ships = new ArrayList<>(container.getAllSubLevels());
        ships.sort(Comparator.comparingDouble(s -> s.logicalPose().position().distanceSquared(from.x, from.y, from.z)));
        switch (who) {
            case "all":
                return ships;
            case "nearest":
                return ships.isEmpty() ? List.of() : List.of(ships.get(0));
            default:
                UUID id = parseUuid(who);
                return ships.stream().filter(s -> s.getUniqueId().equals(id)).toList();
        }
    }

    static UUID parseUuid(String text) {
        try {
            return UUID.fromString(text);
        } catch (IllegalArgumentException e) {
            return null;
        }
    }

    /** Where the ship's relic helm is in its plot, or null if it has none. Never a cached guess: a helm broken or
     *  placed since the last scan inside the same plot bounds makes it scan again. */
    static BlockPos helmPos(ServerLevel level, ServerSubLevel ship) {
        return currentHull(level, ship, level.getGameTime(), true).helm();
    }

    /** The hull scan, rescanned when the helm it remembers is gone (and, for a helm command, when it remembers
     *  none), so nothing acts on or reports a helm that is no longer there. */
    private static Hull currentHull(ServerLevel level, ServerSubLevel ship, long tick, boolean lookForNewHelm) {
        Hull kept = hull(level, ship, tick);
        boolean stillThere = kept.helm() != null && level.getBlockState(kept.helm()).is(RelicHelm.BLOCK.get());
        if (stillThere || (kept.helm() == null && !lookForNewHelm)) {
            return kept;
        }
        HULLS.remove(ship.getUniqueId());
        return hull(level, ship, tick);
    }

    public static boolean forceloaded(ServerLevel level, UUID id) {
        ServerSubLevelContainer container = SubLevelContainer.getContainer(level);
        return container != null && container.getAllTickets().containsKey(id);
    }

    /** What the ship's helm is ordering, +1 ahead, -1 astern, 0 neither or no helm. */
    private static int driveOrder(ServerLevel level, Hull hull) {
        return hull.helm() != null && level.getBlockEntity(hull.helm()) instanceof HelmBlockEntity helm ? helm.driveOrder() : 0;
    }

    public static ShipJson.Sample sample(ServerLevel level, ServerSubLevel ship) {
        long tick = level.getGameTime();
        Hull hull = currentHull(level, ship, tick, false);
        TerrainProbe probe = PROBES.computeIfAbsent(level, l -> new TerrainProbe(TerrainProbe.columnOf(l), SEA_TOP));

        Pose3d pose = ship.logicalPose();
        Quaterniondc q = pose.orientation();
        Vector3d forward = q.transform(new Vector3d(LOCAL_FORWARD));
        Vector3d up = q.transform(new Vector3d(0, 1, 0));
        Attitude attitude = Attitude.of(xyz(forward), xyz(up));

        RigidBodyHandle handle = RigidBodyHandle.of(ship);
        Vector3d velocity = handle != null ? handle.getLinearVelocity(new Vector3d()) : new Vector3d(ship.latestLinearVelocity);
        Vector3d omega = handle != null ? handle.getAngularVelocity(new Vector3d()) : new Vector3d(ship.latestAngularVelocity);
        Vector3d velocityLocal = q.transformInverse(new Vector3d(velocity), new Vector3d());
        double hspeed = Math.hypot(velocity.x, velocity.z);

        Vector3d com = ship.getMassTracker().getCenterOfMass() == null ? new Vector3d() : new Vector3d(ship.getMassTracker().getCenterOfMass());
        double[][] aabb = worldBounds(pose, hull);

        List<Vector3d> bottom = bottomPoints(pose, hull);
        double keel = bottom.stream().mapToDouble(p -> p.y).min().orElse(aabb[0][1]);
        ShipJson.Terrain terrain = terrain(level, probe, pose, hull, bottom, velocity, forward, aabb[1][1], tick,
                driveOrder(level, hull));

        ShipJson.Contacts contacts = new ShipJson.Contacts(ContactLog.count(ship.getUniqueId()), ContactLog.callbacks(),
                ContactLog.terrainCallbacks(), ContactLog.last(ship.getUniqueId(), LAST_CONTACTS),
                ContactLog.first(ship.getUniqueId()));
        JsonObject named = named(level, hull);
        return new ShipJson.Sample(tick, ship.getUniqueId().toString(), ship.getName(), forceloaded(level, ship.getUniqueId()),
                xyz(pose.position()), new double[]{q.x(), q.y(), q.z(), q.w()}, attitude,
                xyz(velocity), xyz(velocityLocal), hspeed, -Math.toDegrees(omega.y), xyz(omega),
                ship.getMassTracker().getMass(), xyz(com), hull.plotMin(), hull.plotMax(),
                aabb[0], aabb[1],
                keel, terrain, helm(level, hull, named), DeepSeas.telemetry(level, ship.getUniqueId(), hull.helm()), contacts, named);
    }

    /**
     * What the helm's laws need to see: the keel and hull heights, the ship's speed and heading, the floor under it,
     * the highest floor surface across the beam at each look-ahead step from the end that leads along the velocity,
     * and the four bumper rays from the same end.
     * Floors are scanned from the sail ceiling down, so a ridge taller than the ship is seen at its true height.
     */
    public record Sensing(double keel, double sailTop, double hspeed, double[] velocity, double[] dir, double[] lead,
                          double heading, double clearanceBelow, double underSurface, double[] distances, double[] surfaces,
                          java.util.Map<String, Double> walls, boolean unloadedBelow) {
        public java.util.List<double[]> samples() {
            java.util.List<double[]> out = new ArrayList<>(distances.length);
            for (int i = 0; i < distances.length; i++) {
                out.add(new double[]{distances[i], surfaces[i]});
            }
            return out;
        }
    }

    public static Sensing sensing(ServerLevel level, ServerSubLevel ship, HelmLaws.Governor gov, int ceilingY, int order) {
        long tick = level.getGameTime();
        Hull hull = currentHull(level, ship, tick, false);
        TerrainProbe probe = PROBES.computeIfAbsent(level, l -> new TerrainProbe(TerrainProbe.columnOf(l), SEA_TOP));
        Pose3d pose = ship.logicalPose();
        Quaterniondc q = pose.orientation();
        Vector3d forward = q.transform(new Vector3d(LOCAL_FORWARD));
        RigidBodyHandle handle = RigidBodyHandle.of(ship);
        Vector3d velocity = handle != null ? handle.getLinearVelocity(new Vector3d()) : new Vector3d(ship.latestLinearVelocity);
        double hspeed = Math.hypot(velocity.x, velocity.z);
        double[] dir = LeadingEnd.travel(velocity.x, velocity.z, forward.x, forward.z, HEADING_SPEED, order);

        List<Vector3d> bottom = bottomPoints(pose, hull);
        double keel = bottom.stream().mapToDouble(p -> p.y).min().orElse(pose.position().y());
        double lowestPlotY = hull.bottomCells().stream().mapToInt(c -> c[1]).min().orElse(hull.plotMin()[1]);
        double sailTop = hull.plotMax()[1] + 1 - lowestPlotY;
        double[][] aabb = worldBounds(pose, hull);
        int minY = level.getMinBuildHeight();
        int fromY = scanTop(ceilingY, aabb[1][1], pose.position().x(), pose.position().z());

        Map<Long, Vector3d> columns = new HashMap<>();
        for (Vector3d p : bottom) {
            long key = ((long) (int) Math.floor(p.x) << 32) ^ ((int) Math.floor(p.z) & 0xffffffffL);
            columns.merge(key, p, (a, b) -> a.y <= b.y ? a : b);
        }
        double clearance = Double.NaN;
        double under = TerrainProbe.NO_SURFACE;
        boolean unloadedBelow = false;
        for (Vector3d p : columns.values()) {
            int x = (int) Math.floor(p.x);
            int z = (int) Math.floor(p.z);
            TerrainProbe.Floor beneath = probe.floorTop(x, z, (int) Math.floor(p.y), minY, tick);
            if (beneath.found() && (Double.isNaN(clearance) || p.y - (beneath.y() + 1) < clearance)) {
                clearance = p.y - (beneath.y() + 1);
            }
            TerrainProbe.Floor full = probe.floorTop(x, z, fromY, minY, tick);
            unloadedBelow |= beneath.unloaded() || full.unloaded();
            if (full.found()) {
                under = Math.max(under, full.y() + 1.0);
            }
        }
        if (unloadedBelow) {
            under = Double.NaN;
        }

        LeadingEnd end = LeadingEnd.of(dir, forward.x, forward.z, hull.plotMin()[0], hull.plotMax()[0]);
        Vector3d lead = leadPoint(pose, hull, end);
        double beam = hull.plotMax()[2] - hull.plotMin()[2] + 1;
        Window window = Window.of(gov);
        double[] surfaces = TerrainProbe.surfaceProfile(probe.column(), lead.x, lead.z, dir[0], dir[1], window.distances(), gov.columns(),
                beam, fromY, minY, SEA_TOP);

        java.util.Map<String, Double> walls = new java.util.LinkedHashMap<>();
        List<Vector3d> origins = bumperOrigins(pose, hull, end);
        for (int i = 0; i < origins.size(); i++) {
            Vector3d from = origins.get(i);
            TerrainProbe.Hit hit = TerrainProbe.rayDistance(probe.column(), from.x, from.y, from.z, dir[0], dir[1], window.reach());
            walls.put(HelmLaws.RAYS.get(i), hit.blocked() ? hit.distance() : null);
        }
        return new Sensing(keel, sailTop, hspeed, xyz(velocity), dir, xyz(lead), Attitude.of(xyz(forward), xyz(q.transform(new Vector3d(0, 1, 0)))).heading(),
                clearance, under, window.distances(), surfaces, walls, unloadedBelow);
    }

    /**
     * Where the floor scans start from: the ceiling the helm holds, or the top of the hull when that is higher. Over a
     * ravine or a vent chamber they start only {@link #RAVINE_OVERHEAD} above the hull: the glass tubes between the domes
     * cross the ravines at the plain's height, and a ship far under one is not under ground that it would have to climb
     * over, which a scan from the ceiling reads. Ground higher than the start is still found, since a scan that begins in
     * solid rock climbs it to its top.
     */
    private static int scanTop(int ceilingY, double hullTop, double x, double z) {
        int top = Math.max(ceilingY, (int) Math.ceil(hullTop));
        return WorldLayers.ravineProfile(x, z) < 1.0 ? Math.min(top, (int) Math.ceil(hullTop) + RAVINE_OVERHEAD) : top;
    }

    /** The middle of the end of the hull that leads, which the look-ahead distances are measured from. */
    private static Vector3d leadPoint(Pose3d pose, Hull hull, LeadingEnd end) {
        double midY = (hull.plotMin()[1] + hull.plotMax()[1] + 1) / 2.0;
        double midZ = (hull.plotMin()[2] + hull.plotMax()[2] + 1) / 2.0;
        return pose.transformPosition(new Vector3d(end.plotX(), midY, midZ));
    }

    private static ShipJson.Terrain terrain(ServerLevel level, TerrainProbe probe, Pose3d pose, Hull hull, List<Vector3d> bottom,
                                            Vector3d velocity, Vector3d forward, double hullTop, long tick, int order) {
        int minY = level.getMinBuildHeight();
        Double clearance = null;
        Integer floorBelow = null;
        double[] clearanceAt = null;
        boolean unloadedBelow = false;
        Map<Long, Vector3d> columns = new HashMap<>();
        for (Vector3d p : bottom) {
            long key = ((long) (int) Math.floor(p.x) << 32) ^ ((int) Math.floor(p.z) & 0xffffffffL);
            columns.merge(key, p, (a, b) -> a.y <= b.y ? a : b);
        }
        for (Vector3d p : columns.values()) {
            TerrainProbe.Floor floor = probe.floorTop((int) Math.floor(p.x), (int) Math.floor(p.z), (int) Math.floor(p.y), minY, tick);
            unloadedBelow |= floor.unloaded();
            if (floor.found() && (clearance == null || p.y - (floor.y() + 1) < clearance)) {
                clearance = p.y - (floor.y() + 1);
                floorBelow = floor.y();
                clearanceAt = xyz(p);
            }
        }

        double[] dir = LeadingEnd.travel(velocity.x, velocity.z, forward.x, forward.z, HEADING_SPEED, order);
        double beam = hull.plotMax()[2] - hull.plotMin()[2] + 1;
        LeadingEnd end = LeadingEnd.of(dir, forward.x, forward.z, hull.plotMin()[0], hull.plotMax()[0]);
        Vector3d lead = leadPoint(pose, hull, end);
        Window window = Window.of(GOVERNOR);
        TerrainProbe.Ahead floorAhead = TerrainProbe.floorMaxAhead(probe.column(), lead.x, lead.z, dir[0], dir[1], window.look(),
                GOVERNOR.step(), GOVERNOR.columns(), beam, scanTop(CEILING_Y, hullTop, pose.position().x(), pose.position().z()), minY, SEA_TOP);

        List<Double> bumpers = new ArrayList<>();
        boolean unloadedAhead = floorAhead.unloaded();
        for (Vector3d from : bumperOrigins(pose, hull, end)) {
            TerrainProbe.Hit hit = TerrainProbe.rayDistance(probe.column(), from.x, from.y, from.z, dir[0], dir[1], window.reach());
            bumpers.add(hit.blocked() ? hit.distance() : null);
            unloadedAhead |= hit.unloaded();
        }
        return new ShipJson.Terrain(clearance, floorBelow, clearanceAt, unloadedBelow, dir,
                floorAhead.floorY() == TerrainProbe.NO_FLOOR ? null : floorAhead.floorY(), floorAhead.distance(), bumpers, unloadedAhead);
    }

    /**
     * The world box around the ship's plot bounds. Sable's own box is only refreshed once per server
     * tick, so it is empty on a ship made in the current tick and stale while the server is frozen.
     */
    private static double[][] worldBounds(Pose3d pose, Hull hull) {
        double[] min = {Double.MAX_VALUE, Double.MAX_VALUE, Double.MAX_VALUE};
        double[] max = {-Double.MAX_VALUE, -Double.MAX_VALUE, -Double.MAX_VALUE};
        for (int i = 0; i < 8; i++) {
            Vector3d corner = pose.transformPosition(new Vector3d(
                    (i & 1) == 0 ? hull.plotMin()[0] : hull.plotMax()[0] + 1,
                    (i & 2) == 0 ? hull.plotMin()[1] : hull.plotMax()[1] + 1,
                    (i & 4) == 0 ? hull.plotMin()[2] : hull.plotMax()[2] + 1));
            double[] c = xyz(corner);
            for (int k = 0; k < 3; k++) {
                min[k] = Math.min(min[k], c[k]);
                max[k] = Math.max(max[k], c[k]);
            }
        }
        return new double[][]{min, max};
    }

    /** The leading end at keel height on the port side, centre and starboard side, and at the top of the ship. */
    private static List<Vector3d> bumperOrigins(Pose3d pose, Hull hull, LeadingEnd end) {
        double lead = end.plotX();
        double keel = hull.plotMin()[1] + 1;
        double z0 = hull.plotMin()[2] + 0.5;
        double z1 = hull.plotMax()[2] + 0.5;
        double midZ = (hull.plotMin()[2] + hull.plotMax()[2] + 1) / 2.0;
        List<Vector3d> origins = new ArrayList<>();
        for (double z : new double[]{z0, midZ, z1}) {
            origins.add(pose.transformPosition(new Vector3d(lead, keel, z)));
        }
        origins.add(pose.transformPosition(new Vector3d(lead, hull.plotMax()[1] + 0.5, midZ)));
        return origins;
    }

    /** The lowest corners of the hull in world space: four per column, from the lowest solid block of each. */
    private static List<Vector3d> bottomPoints(Pose3d pose, Hull hull) {
        List<Vector3d> points = new ArrayList<>(hull.bottomCells().size() * 4);
        for (int[] c : hull.bottomCells()) {
            for (int dx = 0; dx <= 1; dx++) {
                for (int dz = 0; dz <= 1; dz++) {
                    points.add(pose.transformPosition(new Vector3d(c[0] + dx, c[1], c[2] + dz)));
                }
            }
        }
        return points;
    }

    private static Hull hull(ServerLevel level, ServerSubLevel ship, long tick) {
        BoundingBox3ic b = ship.getPlot().getBoundingBox();
        int[] min = {b.minX(), b.minY(), b.minZ()};
        int[] max = {b.maxX(), b.maxY(), b.maxZ()};
        Hull kept = HULLS.get(ship.getUniqueId());
        if (kept != null && tick - kept.tick() < REFRESH_TICKS && java.util.Arrays.equals(kept.plotMin(), min)
                && java.util.Arrays.equals(kept.plotMax(), max)) {
            return kept;
        }
        List<int[]> bottom = new ArrayList<>();
        List<BlockPos> blockEntities = new ArrayList<>();
        List<BlockPos> levers = new ArrayList<>();
        BlockPos helm = null;
        BlockPos.MutableBlockPos pos = new BlockPos.MutableBlockPos();
        for (int x = min[0]; x <= max[0]; x++) {
            for (int z = min[2]; z <= max[2]; z++) {
                boolean lowest = true;
                for (int y = min[1]; y <= max[1]; y++) {
                    BlockState state = level.getBlockState(pos.set(x, y, z));
                    if (state.isAir()) {
                        continue;
                    }
                    // Not blocksMotion(): vanilla forces it off for ladders, yet Sable collides a ladder hanging
                    // under the hull with the floor like any block with a collision box.
                    if (lowest && !state.getCollisionShape(level, pos).isEmpty()) {
                        bottom.add(new int[]{x, y, z});
                        lowest = false;
                    }
                    if (state.hasBlockEntity()) {
                        blockEntities.add(pos.immutable());
                    }
                    if (state.getBlock() instanceof LeverBlock) {
                        levers.add(pos.immutable());
                    }
                    if (state.is(RelicHelm.BLOCK.get())) {
                        helm = pos.immutable();
                    }
                }
            }
        }
        Hull hull = new Hull(tick, min, max, bottom, blockEntities, levers, helm);
        // Ships that were removed or merged are never asked for again; their scans go once they are long stale.
        HULLS.values().removeIf(old -> tick - old.tick() > FORGET_TICKS);
        HULLS.put(ship.getUniqueId(), hull);
        return hull;
    }

    /** The block entities worth reporting, by block id, with the fields to keep. */
    private static JsonObject named(ServerLevel level, Hull hull) {
        Map<String, JsonArray> byId = new TreeMap<>();
        for (BlockPos pos : hull.blockEntities()) {
            BlockEntity be = level.getBlockEntity(pos);
            if (be == null) {
                continue;
            }
            String id = BuiltInRegistries.BLOCK.getKey(be.getBlockState().getBlock()).toString();
            List<String> keys = NbtSubset.NAMED.get(id);
            if (keys == null && be instanceof KineticBlockEntity) {
                keys = NbtSubset.KINETIC;
            }
            if (keys == null) {
                continue;
            }
            CompoundTag tag = be.saveWithoutMetadata(level.registryAccess());
            JsonObject entry = new JsonObject();
            entry.add("pos", ShipJson.array(new int[]{pos.getX(), pos.getY(), pos.getZ()}));
            entry.add("nbt", NbtSubset.of(tag, keys));
            byId.computeIfAbsent(id, k -> new JsonArray()).add(entry);
        }
        for (BlockPos pos : hull.levers()) {
            JsonObject entry = new JsonObject();
            entry.add("pos", ShipJson.array(new int[]{pos.getX(), pos.getY(), pos.getZ()}));
            JsonObject nbt = new JsonObject();
            nbt.addProperty("Powered", level.getBlockState(pos).getValue(LeverBlock.POWERED) ? 1 : 0);
            entry.add("nbt", nbt);
            byId.computeIfAbsent("minecraft:lever", k -> new JsonArray()).add(entry);
        }
        JsonObject out = new JsonObject();
        byId.forEach(out::add);
        return out;
    }

    private static JsonObject helm(ServerLevel level, Hull hull, JsonObject named) {
        if (hull.helm() == null) {
            return null;
        }
        BlockState state = level.getBlockState(hull.helm());
        JsonObject out = new JsonObject();
        out.add("pos", ShipJson.array(new int[]{hull.helm().getX(), hull.helm().getY(), hull.helm().getZ()}));
        out.add("state", properties(state));
        JsonArray entries = named.has("packpack_tweaks:relic_helm") ? named.getAsJsonArray("packpack_tweaks:relic_helm") : null;
        if (entries != null && entries.size() > 0) {
            out.add("nbt", entries.get(0).getAsJsonObject().get("nbt"));
        }
        return out;
    }

    /** The ship's block census and where every block that is not hull or glass sits, in plot coordinates. */
    public static JsonObject blocks(ServerLevel level, ServerSubLevel ship) {
        BoundingBox3ic b = ship.getPlot().getBoundingBox();
        Map<String, Integer> census = new TreeMap<>();
        Map<String, JsonArray> positions = new TreeMap<>();
        BlockPos.MutableBlockPos pos = new BlockPos.MutableBlockPos();
        for (int x = b.minX(); x <= b.maxX(); x++) {
            for (int y = b.minY(); y <= b.maxY(); y++) {
                for (int z = b.minZ(); z <= b.maxZ(); z++) {
                    BlockState state = level.getBlockState(pos.set(x, y, z));
                    if (state.isAir()) {
                        continue;
                    }
                    String id = BuiltInRegistries.BLOCK.getKey(state.getBlock()).toString();
                    census.merge(id, 1, Integer::sum);
                    if (!id.equals(PLATING_HULL) && !id.equals(PLATING_GLASS)) {
                        JsonObject entry = new JsonObject();
                        entry.add("pos", ShipJson.array(new int[]{x, y, z}));
                        entry.add("state", properties(state));
                        positions.computeIfAbsent(id, k -> new JsonArray()).add(entry);
                    }
                }
            }
        }
        JsonObject out = new JsonObject();
        out.addProperty("schema", ShipJson.SCHEMA);
        out.addProperty("uuid", ship.getUniqueId().toString());
        out.add("plot_min", ShipJson.array(new int[]{b.minX(), b.minY(), b.minZ()}));
        out.add("plot_max", ShipJson.array(new int[]{b.maxX(), b.maxY(), b.maxZ()}));
        JsonObject counts = new JsonObject();
        census.forEach(counts::addProperty);
        out.add("census", counts);
        JsonObject where = new JsonObject();
        positions.forEach(where::add);
        out.add("positions", where);
        return out;
    }

    private static JsonObject properties(BlockState state) {
        JsonObject out = new JsonObject();
        for (Property<?> property : state.getProperties()) {
            out.addProperty(property.getName(), state.getValue(property).toString());
        }
        return out;
    }

    private static double[] xyz(org.joml.Vector3dc v) {
        return new double[]{v.x(), v.y(), v.z()};
    }
}
