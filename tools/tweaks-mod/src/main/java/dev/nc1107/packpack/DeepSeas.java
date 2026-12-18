package dev.nc1107.packpack;

import com.google.gson.JsonArray;
import com.google.gson.JsonObject;
import com.mojang.logging.LogUtils;
import net.minecraft.core.BlockPos;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.nbt.CompoundTag;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.level.Level;
import net.minecraft.world.level.block.entity.BlockEntity;
import net.minecraft.world.level.block.state.BlockState;
import org.slf4j.Logger;

import dev.ryanhcode.sable.companion.SubLevelAccess;
import dev.ryanhcode.sable.sublevel.ServerSubLevel;

import java.lang.reflect.Method;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.TreeMap;
import java.util.UUID;
import java.util.concurrent.locks.LockSupport;

/**
 * The helm's view of Deep Seas (create_submarine). The onboard computer is written through its generic
 * NBT path, and the pressure and compartment state is read by reflection, so nothing here is a compile
 * dependency and a Deep Seas that moves a method makes the reading go missing instead of breaking the helm.
 */
final class DeepSeas {
    private static final Logger LOGGER = LogUtils.getLogger();
    static final ResourceLocation COMPUTER = ResourceLocation.parse("create_submarine:command_sub");
    /** The rated depth assumed when Deep Seas cannot say. */
    static final int DEFAULT_HULL_LIMIT = WorldLayers.HULL_RATING_METRES;

    private static final String COMPARTMENT_TRACKER = "com.maxenonyme.createsubmarine.submarine.compartment.CompartmentTracker";
    private static final String PRESSURE_SYSTEM = "com.maxenonyme.createsubmarine.submarine.system.SubmarinePressureSystem";
    private static final String HULL_STRESS_FX = "com.maxenonyme.createsubmarine.submarine.system.HullStressFx";
    private static final String SHAPE_ANALYZER = "com.maxenonyme.createsubmarine.submarine.stress.HullShapeAnalyzer";
    private static final Class<?>[] SHIP_AND_LEVEL = {UUID.class, Level.class};
    private static final Class<?>[] SHIP = {UUID.class};
    private static final Class<?>[] SHIP_AND_POS = {UUID.class, BlockPos.class};

    private DeepSeas() {
    }

    static boolean isComputer(BlockEntity be) {
        return be != null && BuiltInRegistries.BLOCK.getKey(be.getBlockState().getBlock()).equals(COMPUTER);
    }

    static CompoundTag read(ServerLevel level, BlockEntity computer) {
        return computer.saveWithoutMetadata(level.registryAccess());
    }

    /** Sets the computer's TargetDepth the way /data merge does, so the computer notices it like a typed value. */
    static void writeTarget(ServerLevel level, BlockEntity computer, int depth) {
        CompoundTag tag = read(level, computer);
        tag.putInt("TargetDepth", depth);
        computer.loadWithComponents(tag, level.registryAccess());
        computer.setChanged();
        BlockState state = computer.getBlockState();
        level.sendBlockUpdated(computer.getBlockPos(), state, state, 3);
    }

    /** The hull's rated depth in metres as Deep Seas reads it, or the default when it cannot be read yet. */
    static int hullLimit(ServerLevel level, UUID ship) {
        try {
            Object limit = invoke(PRESSURE_SYSTEM, "getWeakestHullDepth", SHIP_AND_LEVEL, ship, level);
            return limit instanceof Integer i && i > 0 ? i : DEFAULT_HULL_LIMIT;
        } catch (ReflectiveOperationException | RuntimeException | LinkageError e) {
            return DEFAULT_HULL_LIMIT;
        }
    }

    /**
     * The pressure and compartment state of a ship for the telemetry, or null when Deep Seas is not there. The cabin
     * is the compartment next to the cell above the helm: "hermetic" alone is true while any small compartment is sealed.
     */
    static JsonObject telemetry(ServerLevel level, UUID ship, BlockPos helmPlot) {
        try {
            Class.forName(COMPARTMENT_TRACKER);
        } catch (ClassNotFoundException | LinkageError e) {
            return null;
        }
        JsonObject out = new JsonObject();
        try {
            Object cabin = helmPlot == null ? null : invoke(COMPARTMENT_TRACKER, "findCompartmentAdjacent", SHIP_AND_POS, ship, helmPlot.above());
            out.addProperty("cabin_sealed", cabin != null && Boolean.TRUE.equals(call(cabin, "sealed")));
            out.addProperty("cabin_internal", cabin == null ? 0 : ((Set<?>) call(cabin, "internal")).size());
            out.addProperty("hermetic", Boolean.TRUE.equals(invoke(COMPARTMENT_TRACKER, "hasAnySealed", SHIP, ship)));
        } catch (ReflectiveOperationException | RuntimeException | LinkageError e) {
            LOGGER.debug("Deep Seas compartment state is unreadable", e);
        }
        try {
            out.addProperty("hull_limit", (Integer) invoke(PRESSURE_SYSTEM, "getWeakestHullDepth", SHIP_AND_LEVEL, ship, level));
            Object weak = invoke(PRESSURE_SYSTEM, "weakestHull", SHIP_AND_LEVEL, ship, level);
            if (weak != null) {
                JsonObject w = new JsonObject();
                w.addProperty("block", BuiltInRegistries.BLOCK.getKey(((BlockState) call(weak, "state")).getBlock()).toString());
                w.addProperty("depth", (Integer) call(weak, "depth"));
                Object factor = invoke(SHAPE_ANALYZER, "factor", SHIP_AND_POS, ship, call(weak, "pos"));
                w.addProperty("factor", ShipJson.round(((Number) factor).doubleValue(), 3));
                out.add("weakest", w);
            }
            out.addProperty("cracks", (Integer) invoke(PRESSURE_SYSTEM, "getCrackCount", SHIP, ship));
            out.add("crack_cells", crackCells(ship));
            out.addProperty("breached", (Boolean) invoke(PRESSURE_SYSTEM, "isBreached", SHIP, ship));
            out.addProperty("doomed", (Boolean) invoke(PRESSURE_SYSTEM, "isDoomed", SHIP, ship));
        } catch (ReflectiveOperationException | RuntimeException | LinkageError e) {
            LOGGER.debug("Deep Seas pressure state is unreadable", e);
        }
        return out;
    }

    /** How far a ship's block has cracked as Deep Seas counts it: 0 for sound, up to {@link RamRule#LAST_CRACK}. */
    static int crackLevel(UUID ship, BlockPos cell) {
        try {
            return crackLevels(ship).getOrDefault(cell, 0);
        } catch (ReflectiveOperationException | RuntimeException | LinkageError e) {
            return 0;
        }
    }

    private static Map<BlockPos, Integer> crackLevels(UUID ship) throws ReflectiveOperationException {
        Object byShip = ((Map<?, ?>) invoke(PRESSURE_SYSTEM, "cracks", new Class<?>[0])).get(ship);
        Map<BlockPos, Integer> levels = new TreeMap<>();
        if (byShip instanceof Map<?, ?> cells) {
            cells.forEach((cell, level) -> {
                if (cell instanceof BlockPos pos && level instanceof Integer i) {
                    levels.put(pos.immutable(), i);
                }
            });
        }
        return levels;
    }

    /** Every cracked block of a ship as [x, y, z, level] in plot space, for the tests that mend them. */
    private static JsonArray crackCells(UUID ship) throws ReflectiveOperationException {
        JsonArray cells = new JsonArray();
        crackLevels(ship).forEach((pos, level) -> {
            JsonArray cell = new JsonArray();
            cell.add(pos.getX());
            cell.add(pos.getY());
            cell.add(pos.getZ());
            cell.add(level);
            cells.add(cell);
        });
        return cells;
    }

    /**
     * Cracks a ship's block the way Deep Seas cracks one a loose girder hits: two levels at most up to its last
     * crack, with the water jets, the sound and the client's crack overlay, and a wrench mends it a level a click.
     * Returns false when Deep Seas is not there or refuses.
     */
    static boolean impact(ServerLevel level, UUID ship, BlockPos cell) {
        try {
            invoke(PRESSURE_SYSTEM, "impact", new Class<?>[]{UUID.class, BlockPos.class, ServerLevel.class}, ship, cell, level);
            return true;
        } catch (ReflectiveOperationException | RuntimeException | LinkageError e) {
            LOGGER.warn("Deep Seas could not crack {} of ship {}", cell, ship, e);
            return false;
        }
    }

    /**
     * A block on the outside of the hull, which is where Deep Seas puts its pressure cracks: one with a face to a cell
     * that is not part of the ship. Without Deep Seas' answer any solid block counts.
     */
    static boolean outerHull(ServerLevel level, UUID ship, BlockPos cell) {
        BlockState state = level.getBlockState(cell);
        if (state.isAir() || state.getFluidState().isSource()) {
            return false;
        }
        for (net.minecraft.core.Direction side : net.minecraft.core.Direction.values()) {
            if (!withinShip(ship, cell.relative(side))) {
                return true;
            }
        }
        return false;
    }

    /** Whether Deep Seas counts a plot cell as part of the ship, inside its hull. Without its answer none is. */
    static boolean withinShip(UUID ship, BlockPos cell) {
        try {
            return Boolean.TRUE.equals(invoke(COMPARTMENT_TRACKER, "isWithinShip", SHIP_AND_POS, ship, cell));
        } catch (ReflectiveOperationException | RuntimeException | LinkageError e) {
            return false;
        }
    }

    /** Whether Deep Seas is installed at all: without it no ship holds pressure and nothing needs guarding. */
    static boolean present() {
        try {
            Class.forName(COMPARTMENT_TRACKER);
            return true;
        } catch (ClassNotFoundException | LinkageError e) {
            return false;
        }
    }

    /**
     * What cutting a ship's block would open, from Deep Seas' compartments, its sea test and its depth. Throws, a
     * reflective or a runtime exception, when any of that cannot be read, which the guard treats as a refusal.
     */
    static HullCut.Verdict cut(ServerSubLevel ship, BlockPos cell) throws ReflectiveOperationException {
        UUID id = ship.getUniqueId();
        Method within = Class.forName(COMPARTMENT_TRACKER).getMethod("isWithinShip", SHIP_AND_POS);
        List<HullCut.Compartment> compartments = new ArrayList<>();
        for (Object compartment : (List<?>) invoke(COMPARTMENT_TRACKER, "getCompartments", SHIP, id)) {
            compartments.add(new HullCut.Compartment(Boolean.TRUE.equals(call(compartment, "sealed")),
                    cells((Set<?>) call(compartment, "hull")), cells((Set<?>) call(compartment, "internal"))));
        }
        int shipDepth = (Integer) invoke(PRESSURE_SYSTEM, "getCachedDepth", SHIP, id);
        var pose = ship.logicalPose();
        double poseY = pose.position().y();
        return HullCut.judge(cell, at -> withinShip(within, id, at), compartments, inside ->
                HullCut.depth(shipDepth, poseY, pose.transformPosition(inside.getCenter()).y));
    }

    private static boolean withinShip(Method within, UUID id, BlockPos cell) {
        try {
            return Boolean.TRUE.equals(within.invoke(null, id, cell));
        } catch (ReflectiveOperationException e) {
            throw new IllegalStateException("Deep Seas' isWithinShip failed", e);
        }
    }

    private static Set<BlockPos> cells(Set<?> raw) {
        Set<BlockPos> cells = new java.util.HashSet<>();
        for (Object cell : raw) {
            if (cell instanceof BlockPos pos) {
                cells.add(pos);
            }
        }
        return cells;
    }

    /** Deep Seas' burst of sparks from a cracked block into the cabin, the one its own pressure cracks make. */
    static void pop(ServerLevel level, ServerSubLevel ship, BlockPos cell, float strength) {
        try {
            invoke(HULL_STRESS_FX, "popAt", new Class<?>[]{ServerLevel.class, UUID.class, SubLevelAccess.class, Level.class,
                    BlockPos.class, float.class}, level, ship.getUniqueId(), ship, level, cell, strength);
        } catch (ReflectiveOperationException | RuntimeException | LinkageError e) {
            LOGGER.debug("Deep Seas' crack sparks are not there", e);
        }
    }


    /** Whether Deep Seas has a compartment scan of the ship yet, which is when its sealed cabin starts to keep a player dry. */
    static boolean hasCompartments(UUID ship) {
        try {
            return !((java.util.List<?>) invoke(COMPARTMENT_TRACKER, "getCompartments", SHIP, ship)).isEmpty();
        } catch (ReflectiveOperationException | RuntimeException | LinkageError e) {
            return false;
        }
    }

    /**
     * Runs Deep Seas' first compartment scan of a ship now, on the server thread, and waits for it, the way its hull
     * controller would a few ticks later: start the scan, collect it when the worker has it, and hand the compartments
     * to the pressure system, which is what the controller does with a finished scan. A scan that finds chunks of the
     * plot missing is started again, as the controller would. Returns whether the ship has compartments afterwards.
     * Deep Seas gone or changed makes this false and leaves the ship to its own scan.
     */
    static boolean prime(ServerLevel level, ServerSubLevel ship, long budgetMillis) {
        UUID id = ship.getUniqueId();
        try {
            Class<?> tracker = Class.forName(COMPARTMENT_TRACKER);
            Method begin = tracker.getMethod("beginScanIfIdle", UUID.class, SubLevelAccess.class);
            Method step = tracker.getMethod("stepScan", UUID.class, SubLevelAccess.class, long.class);
            long deadline = System.nanoTime() + budgetMillis * 1_000_000L;
            while (!hasCompartments(id) && System.nanoTime() < deadline) {
                begin.invoke(null, id, ship);
                if (!Boolean.TRUE.equals(invoke(COMPARTMENT_TRACKER, "isScanActive", SHIP, id))) {
                    return false;
                }
                while (!Boolean.TRUE.equals(step.invoke(null, id, ship, level.getGameTime()))) {
                    if (System.nanoTime() >= deadline) {
                        return false;
                    }
                    LockSupport.parkNanos(500_000L);
                }
            }
            if (!hasCompartments(id)) {
                return false;
            }
            Object compartments = invoke(COMPARTMENT_TRACKER, "getCompartments", SHIP, id);
            for (Method m : Class.forName(PRESSURE_SYSTEM).getMethods()) {
                if (m.getName().equals("setSealedCompartments") && m.getParameterCount() == 2) {
                    m.invoke(null, id, compartments);
                }
            }
            return true;
        } catch (ReflectiveOperationException | RuntimeException | LinkageError e) {
            LOGGER.warn("Deep Seas' compartment scan could not be run early for {}", id, e);
            return false;
        }
    }

    /** The plot cells of every sealed compartment Deep Seas has scanned in a ship, which is where a person can be dry. */
    static List<BlockPos> sealedCells(UUID ship) {
        List<BlockPos> cells = new ArrayList<>();
        try {
            for (Object compartment : (List<?>) invoke(COMPARTMENT_TRACKER, "getCompartments", SHIP, ship)) {
                if (Boolean.TRUE.equals(call(compartment, "sealed"))) {
                    for (Object cell : (Set<?>) call(compartment, "internal")) {
                        if (cell instanceof BlockPos pos) {
                            cells.add(pos);
                        }
                    }
                }
            }
        } catch (ReflectiveOperationException | RuntimeException | LinkageError e) {
            LOGGER.debug("Deep Seas' sealed cells of {} are unreadable", ship, e);
            return List.of();
        }
        return cells;
    }

    /** What Deep Seas has worked out about a ship, as one log line: the scan it is running and what the last one found. */
    static String scanState(UUID ship) {
        try {
            Object lastUpdate = invoke(COMPARTMENT_TRACKER, "lastUpdateTick", SHIP, ship);
            Object active = invoke(COMPARTMENT_TRACKER, "isScanActive", SHIP, ship);
            Object dirty = invoke(COMPARTMENT_TRACKER, "isStructureDirty", SHIP, ship);
            Object rescanning = invoke(COMPARTMENT_TRACKER, "isRescanning", SHIP, ship);
            Object compartments = invoke(COMPARTMENT_TRACKER, "getCompartments", SHIP, ship);
            int sealed = 0;
            for (Object c : (java.util.List<?>) compartments) {
                if (Boolean.TRUE.equals(call(c, "sealed"))) {
                    sealed++;
                }
            }
            return "lastUpdate=" + lastUpdate + " scanActive=" + active + " dirty=" + dirty + " rescanning=" + rescanning
                    + " compartments=" + ((java.util.List<?>) compartments).size() + " sealed=" + sealed;
        } catch (ReflectiveOperationException | RuntimeException | LinkageError e) {
            return "unreadable " + e;
        }
    }

    /** Whether Deep Seas counts a world position as inside a sealed compartment, which is what keeps a player dry. */
    static boolean sealedAt(Level level, net.minecraft.world.phys.Vec3 pos) {
        try {
            return Boolean.TRUE.equals(invoke(COMPARTMENT_TRACKER, "isInSealedExact", new Class<?>[]{Level.class, net.minecraft.world.phys.Vec3.class}, level, pos));
        } catch (ReflectiveOperationException | RuntimeException | LinkageError e) {
            return false;
        }
    }

    /** What Deep Seas says about one plot cell of a ship, and which of its tests the cell fails when it is not sealed. */
    record SealedReading(boolean sealed, String why) {
    }

    /**
     * Test only. The sealed answer for the middle of a plot cell, from the world position it has now, and what its
     * three tests say, as c, s and a with 1 or 0: the cell is in the compartment set, the position is in the ship's
     * world box, and in the all-ships box that is tried first. Reflection on Deep Seas' private state, so it is only ever read by a probe.
     */
    static SealedReading sealedReading(Level level, UUID ship, BlockPos cell, net.minecraft.world.phys.Vec3 world) {
        boolean sealed = sealedAt(level, world);
        if (sealed) {
            return new SealedReading(true, "sealed");
        }
        try {
            Set<?> union = (Set<?>) ((java.util.Map<?, ?>) staticField("SEALED_UNION")).get(ship);
            Object box = ((java.util.Map<?, ?>) staticField("WORLD_AABB")).get(ship);
            Object all = staticField("sealedBounds");
            return new SealedReading(false, "c" + flag(union != null && union.contains(cell)) + "s" + flag(contains(box, world))
                    + "a" + flag(contains(all, world)));
        } catch (ReflectiveOperationException | RuntimeException | LinkageError e) {
            return new SealedReading(false, "unreadable " + e);
        }
    }

    private static int flag(boolean value) {
        return value ? 1 : 0;
    }

    private static boolean contains(Object box, net.minecraft.world.phys.Vec3 at) {
        return box instanceof net.minecraft.world.phys.AABB aabb && aabb.contains(at);
    }

    private static Object staticField(String name) throws ReflectiveOperationException {
        java.lang.reflect.Field field = Class.forName(COMPARTMENT_TRACKER).getDeclaredField(name);
        field.setAccessible(true);
        return field.get(null);
    }

    private static Object invoke(String type, String method, Class<?>[] parameters, Object... arguments) throws ReflectiveOperationException {
        Method m = Class.forName(type).getMethod(method, parameters);
        return m.invoke(null, arguments);
    }

    private static Object call(Object target, String method) throws ReflectiveOperationException {
        Method m = target.getClass().getMethod(method);
        m.setAccessible(true);
        return m.invoke(target);
    }
}
