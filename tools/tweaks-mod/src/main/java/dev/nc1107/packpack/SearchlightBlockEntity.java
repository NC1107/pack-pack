package dev.nc1107.packpack;

import dev.ryanhcode.sable.Sable;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.tags.FluidTags;
import net.minecraft.world.level.ClipContext;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.Blocks;
import net.minecraft.world.level.block.LiquidBlock;
import net.minecraft.world.level.block.entity.BlockEntity;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.phys.HitResult;
import net.minecraft.world.phys.Vec3;
import net.minecraft.world.phys.shapes.CollisionContext;

import javax.annotation.Nullable;
import java.util.ArrayDeque;
import java.util.Arrays;
import java.util.Deque;
import java.util.HashSet;
import java.util.Set;

/**
 * Holds the lamp's {@link SearchlightBeam}s along the line its lens looks down, in the world, whether the lamp is in the
 * world or in a ship's plot. The beams go when the lamp is switched off, broken, unloaded, or its place is not loaded in the
 * world.
 */
public final class SearchlightBlockEntity extends BlockEntity {
    /** The most water a lamp that was set in the sea is drained of once it is in a ship's plot, so a ship's own flooded rooms are never touched. */
    private static final int DRAIN_LIMIT = 256;
    /** How far apart the line is checked for unloaded places before it is cast; a chunk is wider. */
    private static final double LOAD_STEP = 8.0;

    private final SearchlightBeam[] beams = new SearchlightBeam[SearchlightRule.BEAM_COUNT];
    private long lastTicked = Long.MIN_VALUE / 2;

    public SearchlightBlockEntity(BlockPos pos, BlockState state) {
        super(HullSearchlight.BLOCK_ENTITY.get(), pos, state);
    }

    long lastTicked() {
        return lastTicked;
    }

    boolean holds(SearchlightBeam candidate) {
        return Arrays.asList(beams).contains(candidate);
    }

    void serverTick(ServerLevel level) {
        lastTicked = level.getGameTime();
        if (getBlockState().getValue(HullSearchlight.SearchlightBlock.WATERLOGGED) && Sable.HELPER.getContaining(level, worldPosition) != null) {
            dryOut(level);
        }
        tick(level, lastTicked);
    }

    void tick(ServerLevel level, long gameTime) {
        if (!SearchlightRule.due(gameTime, worldPosition.asLong())) {
            return;
        }
        BlockState state = getBlockState();
        if (!state.getValue(HullSearchlight.SearchlightBlock.LIT)) {
            douse();
            return;
        }
        Direction facing = state.getValue(HullSearchlight.SearchlightBlock.FACING);
        Vec3 lens = Sable.HELPER.projectOutOfSubLevel(level, Vec3.atCenterOf(worldPosition));
        if (!level.isPositionEntityTicking(BlockPos.containing(lens))) {
            douse();
            return;
        }
        Vec3 ahead = Sable.HELPER.projectOutOfSubLevel(level, Vec3.atCenterOf(worldPosition).add(facing.getStepX(), facing.getStepY(), facing.getStepZ()));
        double[] aim = SearchlightRule.aim(ahead.x - lens.x, ahead.y - lens.y, ahead.z - lens.z);
        Vec3 direction = new Vec3(aim[0], aim[1], aim[2]);
        Vec3 start = lens.add(direction.scale(SearchlightRule.LENS_CLEARANCE));
        Cast cast = cast(level, start, direction);
        double length = SearchlightRule.litLength(cast.length(), cast.hit());
        boolean levelLens = SearchlightRule.level(ahead.x - lens.x, ahead.y - lens.y, ahead.z - lens.z);
        for (int i = 0; i < beams.length; i++) {
            Vec3 point = start.add(direction.scale(SearchlightRule.stop(i, length)));
            place(level, i, levelLens ? overFloor(level, point) : point);
        }
    }

    private record Cast(double length, boolean hit) {
    }

    /** How far the line goes from {@code start} before it meets a solid surface, and whether it did; an unloaded place ends it like a surface. */
    private Cast cast(ServerLevel level, Vec3 start, Vec3 direction) {
        double reach = SearchlightRule.CAST_LENGTH;
        for (double d = LOAD_STEP; d < SearchlightRule.CAST_LENGTH + LOAD_STEP; d += LOAD_STEP) {
            Vec3 at = start.add(direction.scale(Math.min(d, SearchlightRule.CAST_LENGTH)));
            if (!level.isPositionEntityTicking(BlockPos.containing(at))) {
                reach = Math.min(reach, Math.max(0.0, d - LOAD_STEP));
                break;
            }
        }
        HitResult hit = level.clip(new ClipContext(start, start.add(direction.scale(reach)), ClipContext.Block.COLLIDER, ClipContext.Fluid.NONE, CollisionContext.empty()));
        if (hit.getType() == HitResult.Type.MISS) {
            return new Cast(reach, reach < SearchlightRule.CAST_LENGTH);
        }
        return new Cast(hit.getLocation().distanceTo(start), true);
    }

    /** The point, lowered to {@link SearchlightRule#FLOOR_CLEARANCE} above the first solid surface below it, if there is one near. */
    private static Vec3 overFloor(ServerLevel level, Vec3 point) {
        HitResult floor = level.clip(new ClipContext(point, point.add(0.0, -SearchlightRule.FLOOR_PROBE, 0.0), ClipContext.Block.COLLIDER,
                ClipContext.Fluid.NONE, CollisionContext.empty()));
        if (floor.getType() == HitResult.Type.MISS) {
            return point;
        }
        return new Vec3(point.x, SearchlightRule.hover(point.y, floor.getLocation().y), point.z);
    }

    private void place(ServerLevel level, int index, Vec3 where) {
        SearchlightBeam beam = beams[index];
        if (beam == null || beam.isRemoved()) {
            beam = new SearchlightBeam(HullSearchlight.BEAM.get(), level);
            beam.holdBy(this);
            beam.setPos(where);
            beams[index] = beam;
            level.addFreshEntity(beam);
        } else if (SearchlightRule.moved(where.x - beam.getX(), where.y - beam.getY(), where.z - beam.getZ())) {
            beam.setPos(where);
        }
    }

    private void douse() {
        for (int i = 0; i < beams.length; i++) {
            if (beams[i] != null) {
                beams[i].discard();
                beams[i] = null;
            }
        }
    }

    /**
     * A lamp set in the sea carries its water into a ship's plot, where it would spread into the air around the hull. Such a
     * lamp is made dry and the water that has come out of it is taken back, no further than a few blocks.
     */
    private void dryOut(ServerLevel level) {
        level.setBlock(worldPosition, getBlockState().setValue(HullSearchlight.SearchlightBlock.WATERLOGGED, false), Block.UPDATE_ALL);
        Set<BlockPos> seen = new HashSet<>();
        Deque<BlockPos> queue = new ArrayDeque<>();
        queue.add(worldPosition);
        seen.add(worldPosition);
        int drained = 0;
        while (!queue.isEmpty() && drained < DRAIN_LIMIT) {
            BlockPos at = queue.poll();
            for (Direction side : Direction.values()) {
                BlockPos next = at.relative(side);
                if (seen.add(next) && level.getBlockState(next).getBlock() instanceof LiquidBlock && level.getFluidState(next).is(FluidTags.WATER)) {
                    level.setBlock(next, Blocks.AIR.defaultBlockState(), Block.UPDATE_ALL);
                    queue.add(next);
                    drained++;
                }
            }
        }
    }

    @Override
    public void setRemoved() {
        douse();
        super.setRemoved();
    }
}
