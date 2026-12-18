package dev.nc1107.packpack;

import com.mojang.logging.LogUtils;
import dev.ryanhcode.sable.api.physics.constraint.FixedConstraintConfiguration;
import dev.ryanhcode.sable.api.physics.constraint.FixedConstraintHandle;
import dev.ryanhcode.sable.api.sublevel.SubLevelContainer;
import dev.ryanhcode.sable.companion.math.BoundingBox3ic;
import dev.ryanhcode.sable.sublevel.ServerSubLevel;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.core.registries.BuiltInRegistries;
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
import java.util.HashSet;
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
    /** The nearest dome is looked for again once she has moved this far from where she last looked. */
    private static final double SEARCH_AGAIN = 48.0;
    /** While she eases in, the reef ahead of her hull is cleared this often, in ticks. */
    private static final int CLEAR_EVERY = 4;
    /** Every this many ticks the hold's target is corrected by this share of how far the door is from its berth, to at most TRIM_MAX. */
    private static final int TRIM_EVERY = 20;
    private static final double TRIM_SHARE = 0.5;
    private static final double TRIM_MAX = 3.0;
    private static final double TRIM_BELOW = 0.08;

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
    /**
     * How far the hold's target is moved from the commanded pose so that the door ends up on its berth: the hold is a spring,
     * and the water in her hull and the ballast pumps lean on it, so she sags off the pose she is told to take.
     */
    private final Vector3d trim = new Vector3d();
    /** Where the side door is against where it belongs, for tests: x, y, z and yaw in degrees. */
    private double[] offBerth = new double[4];
    /** Each hull block's offset from the side door's anchor in the ship's own frame, kept while she is held. */
    private List<double[]> hullLocal = List.of();
    /** The airlock found the last time the sub was searched for one, and where she was then: she is asked again after she has moved a way. */
    private BlockPos nearestAirlock;
    private Vector3d searchedAt;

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

    /** A new press of DOCK looks at the berth again: the world around the door may have changed since she last looked. */
    double planGap() {
        return plan.gap();
    }

    double[] offBerth() {
        return offBerth.clone();
    }

    String planWay() {
        return plan.approach() + (plan.hit().isEmpty() ? "" : ", blocked: " + plan.hit());
    }

    double planLift() {
        return plan.lift();
    }

    void switchTo(boolean wanted) {
        if (wanted && !on) {
            planned = false;
        }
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

    /** The airlock of the dome nearest the sub; the one she is berthed at while the helm holds her. */
    private Optional<BlockPos> airlockNear(ServerLevel level, ServerSubLevel ship) {
        if (held && airlock != null) {
            return Optional.of(airlock);
        }
        var at = ship.logicalPose().position();
        if (searchedAt == null || Math.hypot(at.x() - searchedAt.x, at.z() - searchedAt.z) > SEARCH_AGAIN) {
            searchedAt = new Vector3d(at.x(), at.y(), at.z());
            Optional<BlockPos> found = FirstAirlock.locateDome(level, at.x(), at.z()).map(FirstAirlock.Dome::door);
            if (found.isPresent() && !found.get().equals(nearestAirlock)) {
                planned = false;
            }
            nearestAirlock = found.orElse(null);
        }
        return Optional.ofNullable(nearestAirlock);
    }

    void update(ServerLevel level, ServerSubLevel ship, double speed) {
        Optional<BlockPos> nearest = airlockNear(level, ship);
        if (nearest.isEmpty()) {
            state = State.NONE;
            release();
            return;
        }
        BlockPos door = nearest.get();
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
            plan = planFor(level, ship, door, facing, current, tiltOf(ship, yaw), anchorLocal);
            planned = true;
        }
        DockRule.Pose berth = berthOf(door, facing, plan);
        double distance = DockRule.distance(current, berth);
        offBerth = new double[] {current.x() - berth.x(), current.y() - berth.y(), current.z() - berth.z(),
                Math.toDegrees(DockRule.wrap(current.yaw() - berth.yaw()))};
        if (held && commanded != null && DockRule.brokeFree(current, commanded)) {
            LOGGER.info("The sub broke free of the helm's hold at {} ({} m off)", door.toShortString(), Math.round(DockRule.flat(current, commanded)));
            on = false;
        }
        boolean arrived = held && commanded != null && DockRule.arrived(commanded, berth) && distance <= DockRule.SETTLED;
        DockRule.Phase phase = DockRule.phase(current, berth, speed, on, held, arrived, !planned || plan.clear());
        if (!phase.holding()) {
            release();
            state = new State(phase, distance);
            return;
        }
        if (!held) {
            tilt = tiltOf(ship, yaw);
            plan = resume && resumePlan != null ? resumePlan : planFor(level, ship, door, facing, current, tilt, anchorLocal);
            planned = true;
            if (!plan.clear()) {
                LOGGER.info("The helm will not take hold of the sub at {}: no berth clears her hull ({} blocks in the way at the best: {} at gap {} lift {})",
                        door.toShortString(), plan.contacts(), plan.hit(), plan.gap(), plan.lift());
                state = new State(DockRule.Phase.NO_BERTH, distance);
                return;
            }
            held = true;
            hullLocal = hullLocal(level, ship, anchorLocal);
            berth = berthOf(door, facing, plan);
            commanded = resume && DockRule.aligned(current, berth, 0.0) ? berth : current;
            resume = false;
            LOGGER.info("The helm takes hold of the sub for her berth at {}: {} out, {} up, {} blocks too close", door.toShortString(),
                    plan.gap(), plan.lift(), plan.contacts());
        }
        if (!DockRule.arrived(commanded, berth) || handle == null || !handle.isValid()) {
            commanded = DockRule.ease(commanded, berth, facing.getStepX(), facing.getStepZ(), 0.05, plan.approach());
            hold(level, ship, anchorLocal);
        }
        if (level.getGameTime() % CLEAR_EVERY == 0 && (!DockRule.arrived(commanded, berth) || distance > DockRule.SETTLED)) {
            clearReefInHull(level, ship, anchorLocal);
            clearPlants(level, ship);
        }
        if (DockRule.arrived(commanded, berth) && distance > TRIM_BELOW && level.getGameTime() % TRIM_EVERY == 0) {
            trim.add((berth.x() - current.x()) * TRIM_SHARE, (berth.y() - current.y()) * TRIM_SHARE, (berth.z() - current.z()) * TRIM_SHARE);
            if (trim.length() > TRIM_MAX) {
                trim.mul(TRIM_MAX / trim.length());
            }
            hold(level, ship, anchorLocal);
        }
        boolean nowArrived = DockRule.arrived(commanded, berth);
        phase = nowArrived && distance <= DockRule.SETTLED ? DockRule.Phase.LOCKED : DockRule.Phase.EASING;
        if (nowArrived && !cleared) {
            clearReefInHull(level, ship, anchorLocal);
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
                new Vector3d(commanded.x() + trim.x, commanded.y() + trim.y, commanded.z() + trim.z), orientation);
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
        trim.zero();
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
    private static DockRule.Plan planFor(ServerLevel level, ServerSubLevel ship, BlockPos airlock, Direction out, DockRule.Pose from,
                                         double[] tilt, Vector3d anchorLocal) {
        double[][] offsets = hullOffsets(level, ship, airlock, out, tilt, anchorLocal);
        Solids solids = new Solids(level);
        return DockRule.plan(airlock.getX(), airlock.getY(), airlock.getZ(), out.getStepX(), out.getStepZ(), offsets, solids::near, from,
                solids::at);
    }

    /** Each hull block's offset from the side door's anchor once she lies at the berth's heading, with the trim she has. */
    private static double[][] hullOffsets(ServerLevel level, ServerSubLevel ship, BlockPos airlock, Direction out, double[] tilt,
                                          Vector3d anchorLocal) {
        DockRule.Pose flat = DockRule.berth(airlock.getX(), airlock.getY(), airlock.getZ(), out.getStepX(), out.getStepZ(), DockRule.GAP, 0);
        return rotated(hullLocal(level, ship, anchorLocal), new Quaterniond().rotationY(flat.yaw()).mul(new Quaterniond(tilt[0], tilt[1], tilt[2], tilt[3])));
    }

    private static List<double[]> hullLocal(ServerLevel level, ServerSubLevel ship, Vector3d anchorLocal) {
        BoundingBox3ic box = ship.getPlot().getBoundingBox();
        List<double[]> offsets = new ArrayList<>();
        for (BlockPos cell : BlockPos.betweenClosed(box.minX(), box.minY(), box.minZ(), box.maxX(), box.maxY(), box.maxZ())) {
            if (!level.getBlockState(cell).isAir()) {
                offsets.add(new double[] {cell.getX() + 0.5 - anchorLocal.x, cell.getY() + 0.5 - anchorLocal.y, cell.getZ() + 0.5 - anchorLocal.z});
            }
        }
        return offsets;
    }

    private static double[][] rotated(List<double[]> local, Quaterniond orientation) {
        double[][] turned = new double[local.size()][];
        for (int i = 0; i < turned.length; i++) {
            Vector3d offset = orientation.transform(new Vector3d(local.get(i)[0], local.get(i)[1], local.get(i)[2]));
            turned[i] = new double[] {offset.x, offset.y, offset.z};
        }
        return turned;
    }

    /**
     * Clears the reef (coral and the plants of the sea floor) in and beside the cells her hull is commanded to, so her
     * way in is open as she goes: the planner leaves the reef out of its count because the helm clears it.
     */
    private void clearReefInHull(ServerLevel level, ServerSubLevel ship, Vector3d anchorLocal) {
        Quaterniond wanted = new Quaterniond().rotationY(commanded.yaw()).mul(new Quaterniond(tilt[0], tilt[1], tilt[2], tilt[3]));
        Set<Long> seen = new HashSet<>();
        clearReefAround(level, wanted, new Vector3d(commanded.x(), commanded.y(), commanded.z()), seen);
        var pose = ship.logicalPose();
        clearReefAround(level, new Quaterniond(pose.orientation()), pose.transformPosition(new Vector3d(anchorLocal)), seen);
    }

    private void clearReefAround(ServerLevel level, Quaterniond orientation, Vector3d anchor, Set<Long> seen) {
        for (double[] offset : rotated(hullLocal, orientation)) {
            BlockPos cell = BlockPos.containing(anchor.x + offset[0], anchor.y + offset[1], anchor.z + offset[2]);
            for (BlockPos near : BlockPos.betweenClosed(cell.offset(-NEAR - 1, -NEAR - 1, -NEAR - 1), cell.offset(NEAR + 1, NEAR + 1, NEAR + 1))) {
                if (seen.add(near.asLong()) && clearableAt(level, near)) {
                    level.setBlock(near, Blocks.WATER.defaultBlockState(), Block.UPDATE_ALL);
                }
            }
        }
    }

    /**
     * A berth is clear when no hull block is this many cells from anything solid: the collision skin pushes a hull that is
     * closer. The airlock's pier puts its door at a docked sub's door height with her keel this far over the basin's bottom.
     */
    private static final int NEAR = WorldLayers.DOCK_CLEARANCE;

    /** What the world has in each cell, read once: a cell is solid when it holds a block with collision, blocked when anything solid is within NEAR cells of it. */
    private static final class Solids {
        private final ServerLevel level;
        private final Map<Long, Boolean> solid = new HashMap<>();

        Solids(ServerLevel level) {
            this.level = level;
        }

        boolean at(int x, int y, int z) {
            return solid.computeIfAbsent(BlockPos.asLong(x, y, z), key -> solidAt(level, BlockPos.of(key)));
        }

        boolean near(int x, int y, int z) {
            for (int dx = -NEAR; dx <= NEAR; dx++) {
                for (int dy = -NEAR; dy <= NEAR; dy++) {
                    for (int dz = -NEAR; dz <= NEAR; dz++) {
                        if (at(x + dx, y + dy, z + dz)) {
                            return true;
                        }
                    }
                }
            }
            return false;
        }
    }

    /** The world blocks that keep the planned berth from being clear: the hull cells' neighbours that are solid. Only for tests and probes. */
    List<BlockPos> planBlockers(ServerLevel level, ServerSubLevel ship) {
        if (airlock == null || doorCell == null || tilt == null) {
            return List.of();
        }
        double[][] offsets = hullOffsets(level, ship, airlock, out, tilt, anchorOf(doorCell));
        DockRule.Pose anchor = berthOf(airlock, out, plan);
        Set<BlockPos> found = new LinkedHashSet<>();
        for (double[] offset : offsets) {
            BlockPos cell = BlockPos.containing(anchor.x() + offset[0], anchor.y() + offset[1], anchor.z() + offset[2]);
            for (BlockPos near : BlockPos.betweenClosed(cell.offset(-1, -1, -1), cell.offset(1, 1, 1))) {
                if (solidAt(level, near)) {
                    found.add(near.immutable());
                }
            }
        }
        return List.copyOf(found);
    }

    private static boolean solidAt(ServerLevel level, BlockPos pos) {
        if (!level.hasChunkAt(pos)) {
            return false;
        }
        BlockState state = level.getBlockState(pos);
        return !state.getCollisionShape(level, pos).isEmpty() && !isReef(state);
    }

    /**
     * Coral of any mod, living or a block of it, and sea pickles (which have a collision box): the reef grows right up to the
     * domes, and a hull pressed on one is pushed off her berth, so the helm clears it rather than refuse a berth.
     */
    private static boolean isReef(BlockState state) {
        String name = BuiltInRegistries.BLOCK.getKey(state.getBlock()).getPath();
        return name.contains("coral") || name.contains("sea_pickle");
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

    /** Every block that is not air or water within {@code margin} cells of a hull block, reef and plants too: what could be touching her. Only for probes. */
    List<BlockPos> anythingNear(ServerLevel level, ServerSubLevel ship, int margin) {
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
                BlockState state = level.hasChunkAt(near) ? level.getBlockState(near) : Blocks.AIR.defaultBlockState();
                if (!state.isAir() && !(state.getBlock() instanceof LiquidBlock)) {
                    found.add(near.immutable());
                }
            }
        }
        return List.copyOf(found);
    }

    /**
     * The sea floor's plants and reef that stand where she lies, in the cabin's air as well as her hull: a plant has no collision, but a
     * player's right-click on the side door from inside is taken by the plant in front of their eyes instead.
     */
    List<BlockPos> plantsInHull(ServerLevel level, ServerSubLevel ship) {
        BoundingBox3ic box = ship.getPlot().getBoundingBox();
        var pose = ship.logicalPose();
        Set<BlockPos> found = new LinkedHashSet<>();
        for (BlockPos cell : BlockPos.betweenClosed(box.minX(), box.minY(), box.minZ(), box.maxX(), box.maxY(), box.maxZ())) {
            Vector3d at = pose.transformPosition(new Vector3d(cell.getX() + 0.5, cell.getY() + 0.5, cell.getZ() + 0.5));
            BlockPos world = BlockPos.containing(at.x, at.y, at.z);
            if (clearableAt(level, world)) {
                found.add(world);
            }
        }
        return List.copyOf(found);
    }

    private static boolean clearableAt(ServerLevel level, BlockPos pos) {
        if (!level.hasChunkAt(pos)) {
            return false;
        }
        BlockState state = level.getBlockState(pos);
        return !state.isAir() && !(state.getBlock() instanceof LiquidBlock) && !state.hasBlockEntity()
                && (state.getCollisionShape(level, pos).isEmpty() || isReef(state));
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
