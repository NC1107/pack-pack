package dev.nc1107.packpack;

import dev.ryanhcode.sable.Sable;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.level.block.entity.BlockEntity;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.phys.Vec3;

import javax.annotation.Nullable;

/**
 * Holds the lamp's {@link SearchlightBeam} where the lens points, in the world, whether the lamp is in the world or in a
 * ship's plot. The beam goes when the lamp is switched off, broken, unloaded, or its place is not loaded in the world.
 */
public final class SearchlightBlockEntity extends BlockEntity {
    @Nullable
    private SearchlightBeam beam;
    private long lastTicked = Long.MIN_VALUE / 2;

    public SearchlightBlockEntity(BlockPos pos, BlockState state) {
        super(HullSearchlight.BLOCK_ENTITY.get(), pos, state);
    }

    long lastTicked() {
        return lastTicked;
    }

    boolean holds(SearchlightBeam candidate) {
        return beam == candidate;
    }

    void serverTick(ServerLevel level) {
        lastTicked = level.getGameTime();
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
        Vec3 tip = Vec3.atCenterOf(worldPosition).add(facing.getStepX() * SearchlightRule.BEAM_DISTANCE,
                facing.getStepY() * SearchlightRule.BEAM_DISTANCE, facing.getStepZ() * SearchlightRule.BEAM_DISTANCE);
        Vec3 where = Sable.HELPER.projectOutOfSubLevel(level, tip);
        if (!level.isPositionEntityTicking(BlockPos.containing(where))) {
            douse();
            return;
        }
        if (beam == null || beam.isRemoved()) {
            beam = new SearchlightBeam(HullSearchlight.BEAM.get(), level);
            beam.holdBy(this);
            beam.setPos(where);
            level.addFreshEntity(beam);
        } else if (SearchlightRule.moved(where.x - beam.getX(), where.y - beam.getY(), where.z - beam.getZ())) {
            beam.setPos(where);
        }
    }

    private void douse() {
        if (beam != null) {
            beam.discard();
            beam = null;
        }
    }

    @Override
    public void setRemoved() {
        douse();
        super.setRemoved();
    }
}
