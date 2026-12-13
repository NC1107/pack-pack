package dev.nc1107.packpack;

import com.mojang.logging.LogUtils;
import dev.ryanhcode.sable.api.physics.constraint.FixedConstraintConfiguration;
import dev.ryanhcode.sable.api.physics.constraint.FixedConstraintHandle;
import dev.ryanhcode.sable.api.sublevel.SubLevelContainer;
import dev.ryanhcode.sable.companion.math.BoundingBox3ic;
import dev.ryanhcode.sable.sublevel.ServerSubLevel;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.nbt.CompoundTag;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.Blocks;
import net.minecraft.world.level.block.DoorBlock;
import net.minecraft.world.level.block.LiquidBlock;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.block.state.properties.DoubleBlockHalf;
import org.joml.Quaterniond;
import org.joml.Vector3d;
import org.slf4j.Logger;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.Set;

/**
 * One helm's hold on the sub at a dome's airlock: it finds the berth beside the first airlock and where the sub's side
 * door is against it, eases her in when the helm is told to DOCK and holds her there with a Sable fixed constraint to
 * the world, and lets her go on DOCK off or when she is knocked loose. The numbers and the decisions are {@link DockRule}.
 */
final class Docking {
    private static final Logger LOGGER = LogUtils.getLogger();
    /** Farther than this from the airlock the helm does not look at the dock at all. */
    private static final double WATCH_RANGE = DockRule.CAPTURE + 40.0;
    /** The berth is planned from this close, where the world around it is loaded. */
    private static final double PLAN_RANGE = 60.0;

    /** What a tick of docking says for the helm to act on. */
    record State(DockRule.Phase phase, double distance) {
        static final State NONE = new State(DockRule.Phase.FAR, Double.NaN);
    }

    private boolean on;
    private boolean held;
    /** Held when the world was saved: she is still berthed when it loads, so the helm takes her straight back to the berth. */
    private boolean resume;
    private DockRule.Pose commanded;
    private double[] tilt;
    private FixedConstraintHandle handle;
    private BlockPos doorCell;
    private BlockPos airlock;
    private Direction out;
    private DockRule.Plan plan = new DockRule.Plan(DockRule.GAP, 0.0, 0);
    /** The plan saved with a held world, which she takes straight back to. */
    private DockRule.Plan resumePlan;
    /** The plan was made for this approach; it is made again when she takes hold, with the trim she has then. */
    private boolean planned;
    /** The plants under her have been cleared for this berthing. */
    private boolean cleared;
    private State state = State.NONE;

    boolean on() {
        return on;
    }

    State state() {
        return state;
    }

    /** True from the moment the helm has taken hold of her until it lets go: the helm stands down meanwhile. */
    boolean holding() {
        return held;
    }

    /** The sub is docked for passage: DOCK is on, she has arrived and the constraint holds. */
    boolean locked() {
        return held && state.phase() == DockRule.Phase.LOCKED;
    }

    /** How many hull blocks the planned berth leaves in cells too close to the world: 0 when she clears everything. */
    int planContacts() {
        return plan.contacts();
    }

    void switchTo(boolean wanted) {
        on = wanted;
    }

    /** The side door's lower half and the airlock door it is berthed at, for the passage. */
    Optional<BlockPos> doorCell() {
        return Optional.ofNullable(doorCell);
    }

    Optional<BlockPos> airlock() {
        return Optional.ofNullable(airlock);
    }

    Direction out() {
        return out;
    }

    void update(ServerLevel level, ServerSubLevel ship, double speed) {
        Optional<BlockPos> first = FirstAirlock.of(level.getServer());
        if (first.isEmpty()) {
            state = State.NONE;
            release();
            return;
        }
        BlockPos door = first.get();
        var at = ship.logicalPose().position();
        double rough = Math.hypot(door.getX() + 0.5 - at.x(), door.getZ() + 0.5 - at.z());
        if (rough > WATCH_RANGE && !held) {
            state = new State(DockRule.Phase.FAR, rough);
            planned = false;
            plan = new DockRule.Plan(DockRule.GAP, 0.0, 0);
            return;
        }
        Direction facing = facing(level, door);
        BlockPos side = sideDoor(level, ship);
        if (facing == null || side == null) {
            state = new State(DockRule.Phase.FAR, rough);
            release();
            return;
        }
        airlock = door;
        out = facing;
        doorCell = side;
        Vector3d anchorLocal = anchorOf(side);
        Vector3d anchor = ship.logicalPose().transformPosition(new Vector3d(anchorLocal));
        double yaw = yawOf(ship);
        DockRule.Pose current = new DockRule.Pose(anchor.x, anchor.y, anchor.z, yaw);
        if (!held && !planned && rough <= PLAN_RANGE) {
            plan = planFor(level, ship, door, facing, side, tiltOf(ship, yaw), anchorLocal);
            planned = true;
        }
        DockRule.Pose berth = berthOf(door, facing, plan);
        double distance = DockRule.distance(current, berth);
        if (held && commanded != null && DockRule.brokeFree(current, commanded)) {
            LOGGER.info("The sub broke free of the helm's hold at {} ({} m off)", door.toShortString(), Math.round(DockRule.flat(current, commanded)));
            on = false;
        }
        boolean arrived = held && commanded != null && DockRule.arrived(commanded, berth);
        DockRule.Phase phase = DockRule.phase(current, berth, speed, on, held, arrived);
        if (!phase.holding()) {
            release();
            state = new State(phase, distance);
            return;
        }
        if (!held) {
            held = true;
            tilt = tiltOf(ship, yaw);
            plan = resume && resumePlan != null ? resumePlan : planFor(level, ship, door, facing, side, tilt, anchorLocal);
            berth = berthOf(door, facing, plan);
            commanded = resume && DockRule.aligned(current, berth, 0.0) ? berth : current;
            resume = false;
            LOGGER.info("The helm takes hold of the sub for her berth at {}: {} out, {} up, {} blocks too close", door.toShortString(),
                    plan.gap(), plan.lift(), plan.contacts());
        }
        if (!DockRule.arrived(commanded, berth) || handle == null || !handle.isValid()) {
            commanded = DockRule.ease(commanded, berth, facing.getStepX(), facing.getStepZ(), 0.05);
            hold(level, ship, anchorLocal);
        }
        boolean nowArrived = DockRule.arrived(commanded, berth);
        phase = nowArrived ? DockRule.Phase.LOCKED : DockRule.Phase.EASING;
        if (nowArrived && !cleared) {
            clearPlants(level, ship);
            cleared = true;
        }
        state = new State(phase, distance);
    }

    private void hold(ServerLevel level, ServerSubLevel ship, Vector3d anchorLocal) {
        if (handle != null && handle.isValid()) {
            handle.remove();
        }
        Quaterniond orientation = new Quaterniond().rotationY(commanded.yaw()).mul(new Quaterniond(tilt[0], tilt[1], tilt[2], tilt[3])).conjugate();
        FixedConstraintConfiguration config = new FixedConstraintConfiguration(anchorLocal,
                new Vector3d(commanded.x(), commanded.y(), commanded.z()), orientation);
        handle = SubLevelContainer.getContainer(level).physicsSystem().getPipeline().addConstraint(ship, null, config);
        if (handle == null) {
            LOGGER.warn("Sable refused the dock constraint for the sub");
        }
    }

    /** Lets her go: the constraint is taken off, and the helm resumes. */
    void release() {
        if (handle != null) {
            if (handle.isValid()) {
                handle.remove();
            }
            handle = null;
        }
        if (held) {
            LOGGER.info("The helm lets go of the sub");
        }
        held = false;
        commanded = null;
        cleared = false;
    }

    private static DockRule.Pose berthOf(BlockPos door, Direction facing, DockRule.Plan plan) {
        return DockRule.berth(door.getX(), door.getY(), door.getZ(), facing.getStepX(), facing.getStepZ(), plan.gap(), plan.lift());
    }

    private static Vector3d anchorOf(BlockPos lowerHalf) {
        return new Vector3d(lowerHalf.getX() + 0.5, lowerHalf.getY() + 0.5, lowerHalf.getZ() + 0.5);
    }

    private static double yawOf(ServerSubLevel ship) {
        Vector3d bow = ship.logicalPose().orientation().transform(new Vector3d(ShipSense.LOCAL_FORWARD));
        return Math.atan2(-bow.z, bow.x);
    }

    /** What the ship's orientation is on top of a pure turn about the vertical, so a held sub keeps the trim she had. */
    private static double[] tiltOf(ServerSubLevel ship, double yaw) {
        Quaterniond tilt = new Quaterniond().rotationY(yaw).conjugate().mul(new Quaterniond(ship.logicalPose().orientation()));
        return new double[] {tilt.x, tilt.y, tilt.z, tilt.w};
    }

    private static Direction facing(ServerLevel level, BlockPos door) {
        if (!level.hasChunkAt(door)) {
            return null;
        }
        BlockState state = level.getBlockState(door);
        return state.is(DomeAirlock.DOOR.get()) ? state.getValue(DomeAirlock.AirlockDoor.FACING) : null;
    }

    /** The lower half of the sub's side door: the relic door that lies furthest to starboard. */
    private BlockPos sideDoor(ServerLevel level, ServerSubLevel ship) {
        if (doorCell != null && level.getBlockState(doorCell).is(RelicBlocks.RELIC_DOOR.get())) {
            return doorCell;
        }
        BoundingBox3ic box = ship.getPlot().getBoundingBox();
        BlockPos best = null;
        for (BlockPos pos : BlockPos.betweenClosed(box.minX(), box.minY(), box.minZ(), box.maxX(), box.maxY(), box.maxZ())) {
            BlockState state = level.getBlockState(pos);
            if (state.is(RelicBlocks.RELIC_DOOR.get()) && state.getValue(DoorBlock.HALF) == DoubleBlockHalf.LOWER
                    && (best == null || pos.getZ() > best.getZ())) {
                best = pos.immutable();
            }
        }
        return best;
    }

    /**
     * The nearest berth her hull clears at the heading and trim she will have there: every hull block's offset from the door
     * is turned the way she will lie, and a cell counts as blocked when anything solid in the world is in it or beside it.
     */
    private static DockRule.Plan planFor(ServerLevel level, ServerSubLevel ship, BlockPos airlock, Direction out, BlockPos side,
                                         double[] tilt, Vector3d anchorLocal) {
        DockRule.Pose flat = DockRule.berth(airlock.getX(), airlock.getY(), airlock.getZ(), out.getStepX(), out.getStepZ(), DockRule.GAP, 0);
        Quaterniond orientation = new Quaterniond().rotationY(flat.yaw()).mul(new Quaterniond(tilt[0], tilt[1], tilt[2], tilt[3]));
        BoundingBox3ic box = ship.getPlot().getBoundingBox();
        List<double[]> offsets = new ArrayList<>();
        for (BlockPos cell : BlockPos.betweenClosed(box.minX(), box.minY(), box.minZ(), box.maxX(), box.maxY(), box.maxZ())) {
            if (!level.getBlockState(cell).isAir()) {
                Vector3d offset = orientation.transform(new Vector3d(cell.getX() + 0.5, cell.getY() + 0.5, cell.getZ() + 0.5).sub(anchorLocal));
                offsets.add(new double[] {offset.x, offset.y, offset.z});
            }
        }
        Map<Long, Boolean> solid = new HashMap<>();
        DockRule.Blocked blocked = (x, y, z) -> {
            for (int dx = -1; dx <= 1; dx++) {
                for (int dy = -1; dy <= 1; dy++) {
                    for (int dz = -1; dz <= 1; dz++) {
                        if (solid.computeIfAbsent(BlockPos.asLong(x + dx, y + dy, z + dz), key -> solidAt(level, BlockPos.of(key)))) {
                            return true;
                        }
                    }
                }
            }
            return false;
        };
        return DockRule.plan(airlock.getX(), airlock.getY(), airlock.getZ(), out.getStepX(), out.getStepZ(),
                offsets.toArray(new double[0][]), blocked);
    }

    private static boolean solidAt(ServerLevel level, BlockPos pos) {
        return level.hasChunkAt(pos) && !level.getBlockState(pos).getCollisionShape(level, pos).isEmpty();
    }

    /**
     * The world blocks her hull cells lie in or within {@code margin} blocks of, by the cell each hull block's centre has in
     * the world now: what a berth must keep empty. Only meant for tests and probes, it reads the whole plot.
     */
    List<BlockPos> hullContacts(ServerLevel level, ServerSubLevel ship, int margin) {
        BoundingBox3ic box = ship.getPlot().getBoundingBox();
        var pose = ship.logicalPose();
        Set<BlockPos> found = new LinkedHashSet<>();
        for (BlockPos cell : BlockPos.betweenClosed(box.minX(), box.minY(), box.minZ(), box.maxX(), box.maxY(), box.maxZ())) {
            if (level.getBlockState(cell).isAir()) {
                continue;
            }
            Vector3d at = pose.transformPosition(new Vector3d(cell.getX() + 0.5, cell.getY() + 0.5, cell.getZ() + 0.5));
            BlockPos world = BlockPos.containing(at.x, at.y, at.z);
            for (BlockPos near : BlockPos.betweenClosed(world.offset(-margin, -margin, -margin), world.offset(margin, margin, margin))) {
                if (solidAt(level, near)) {
                    found.add(near.immutable());
                }
            }
        }
        return List.copyOf(found);
    }

    /**
     * The plants of the sea floor that stand where she lies, in the cabin's air as well as her hull: they have no collision, but a
     * player's right-click on the side door from inside is taken by the plant in front of their eyes instead.
     */
    List<BlockPos> plantsInHull(ServerLevel level, ServerSubLevel ship) {
        BoundingBox3ic box = ship.getPlot().getBoundingBox();
        var pose = ship.logicalPose();
        Set<BlockPos> found = new LinkedHashSet<>();
        for (BlockPos cell : BlockPos.betweenClosed(box.minX(), box.minY(), box.minZ(), box.maxX(), box.maxY(), box.maxZ())) {
            Vector3d at = pose.transformPosition(new Vector3d(cell.getX() + 0.5, cell.getY() + 0.5, cell.getZ() + 0.5));
            BlockPos world = BlockPos.containing(at.x, at.y, at.z);
            if (plantAt(level, world)) {
                found.add(world);
            }
        }
        return List.copyOf(found);
    }

    private static boolean plantAt(ServerLevel level, BlockPos pos) {
        if (!level.hasChunkAt(pos)) {
            return false;
        }
        BlockState state = level.getBlockState(pos);
        return !state.isAir() && !(state.getBlock() instanceof LiquidBlock) && state.getCollisionShape(level, pos).isEmpty()
                && state.getDestroySpeed(level, pos) == 0.0f && !state.hasBlockEntity();
    }

    private void clearPlants(ServerLevel level, ServerSubLevel ship) {
        for (BlockPos plant : plantsInHull(level, ship)) {
            level.setBlock(plant, Blocks.WATER.defaultBlockState(), Block.UPDATE_ALL);
        }
    }

    // ---- save and load ------------------------------------------------------------------------------------

    void save(CompoundTag tag) {
        CompoundTag dock = new CompoundTag();
        dock.putBoolean("On", on);
        dock.putBoolean("Held", held);
        if (held) {
            dock.putDouble("Gap", plan.gap());
            dock.putDouble("Lift", plan.lift());
        }
        tag.put("Dock", dock);
    }

    void load(CompoundTag tag) {
        CompoundTag dock = tag.getCompound("Dock");
        on = dock.getBoolean("On");
        resume = dock.getBoolean("Held");
        resumePlan = resume && dock.contains("Gap") ? new DockRule.Plan(dock.getDouble("Gap"), dock.getDouble("Lift"), 0) : null;
    }
}
