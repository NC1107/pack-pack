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
import net.minecraft.world.level.levelgen.Heightmap;
import net.minecraft.world.level.block.DoorBlock;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.block.state.properties.DoubleBlockHalf;
import org.joml.Quaterniond;
import org.joml.Vector3d;
import org.slf4j.Logger;

import java.util.Optional;

/**
 * One helm's hold on the sub at a dome's airlock: it finds the berth beside the first airlock and where the sub's side
 * door is against it, eases her in when the helm is told to DOCK and holds her there with a Sable fixed constraint to
 * the world, and lets her go on DOCK off or when she is knocked loose. The numbers and the decisions are {@link DockRule}.
 */
final class Docking {
    private static final Logger LOGGER = LogUtils.getLogger();
    /** How far along her bow the floor is read for the lift, to either side of the berth, and how often. */
    private static final double FLOOR_REACH = 12.0;
    private static final double FLOOR_STEP = 3.0;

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
    private double lift = Double.NaN;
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
        if (rough > DockRule.CAPTURE + 40.0 && !held) {
            state = new State(DockRule.Phase.FAR, rough);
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
        if (Double.isNaN(lift) || !held) {
            lift = liftFor(level, ship, door, facing, side);
        }
        DockRule.Pose berth = DockRule.berth(door.getX(), door.getY(), door.getZ(), facing.getStepX(), facing.getStepZ(), lift);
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
            commanded = resume && DockRule.aligned(current, berth, 0.0) ? berth : current;
            resume = false;
            tilt = tiltOf(ship, yaw);
            LOGGER.info("The helm takes hold of the sub for her berth at {}", door.toShortString());
        }
        if (!DockRule.arrived(commanded, berth) || handle == null || !handle.isValid()) {
            commanded = DockRule.ease(commanded, berth, 0.05);
            hold(level, ship, anchorLocal);
        }
        boolean nowArrived = DockRule.arrived(commanded, berth);
        phase = nowArrived ? DockRule.Phase.LOCKED : DockRule.Phase.EASING;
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
        lift = Double.NaN;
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

    /** How far to raise the berth so her keel clears the highest floor under her bow-to-stern line there. */
    private static double liftFor(ServerLevel level, ServerSubLevel ship, BlockPos airlock, Direction out, BlockPos side) {
        boolean spreadAlongZ = out.getStepX() != 0;
        DockRule.Pose flat = DockRule.berth(airlock.getX(), airlock.getY(), airlock.getZ(), out.getStepX(), out.getStepZ(), 0);
        double floorTop = Double.NEGATIVE_INFINITY;
        for (double d = -FLOOR_REACH; d <= FLOOR_REACH; d += FLOOR_STEP) {
            int x = (int) Math.floor(flat.x() + (spreadAlongZ ? 0 : d));
            int z = (int) Math.floor(flat.z() + (spreadAlongZ ? d : 0));
            if (level.hasChunkAt(new BlockPos(x, airlock.getY(), z))) {
                floorTop = Math.max(floorTop, level.getHeight(Heightmap.Types.OCEAN_FLOOR, x, z));
            }
        }
        if (Double.isInfinite(floorTop)) {
            return 0.0;
        }
        double doorOverKeel = side.getY() + 0.5 - ship.getPlot().getBoundingBox().minY();
        return DockRule.lift(floorTop, flat.y(), doorOverKeel);
    }

    // ---- save and load ------------------------------------------------------------------------------------

    void save(CompoundTag tag) {
        CompoundTag dock = new CompoundTag();
        dock.putBoolean("On", on);
        dock.putBoolean("Held", held);
        tag.put("Dock", dock);
    }

    void load(CompoundTag tag) {
        CompoundTag dock = tag.getCompound("Dock");
        on = dock.getBoolean("On");
        resume = dock.getBoolean("Held");
    }
}
