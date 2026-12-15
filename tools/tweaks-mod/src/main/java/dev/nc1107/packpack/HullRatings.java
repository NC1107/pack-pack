package dev.nc1107.packpack;

import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.world.level.BlockGetter;
import net.minecraft.world.level.block.Blocks;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.material.Fluids;

import java.util.Optional;

/**
 * Whether every block on the start sub's outside is rated for the depth she lifts from. Deep Seas locks the ballast pumps
 * while any hull block is rated below the depth it sits at, and the crater is about 190 m down, so one unrated block
 * on her (a stone, a trapdoor) leaves her on the floor until the pressure has crushed it, or for good when it survives.
 */
final class HullRatings {
    /** The deepest the water column over the box is followed; the start is far shallower than this. */
    private static final int MAX_COLUMN = 512;

    /** The first block on the outside of the hull that is rated for less than the depth it sits at, with its rating and that depth. */
    record Weak(BlockPos pos, BlockState state, int rating, int depth) {
    }

    private HullRatings() {
    }

    static Optional<Weak> weakest(BlockGetter level, BlockPos from, BlockPos to) {
        if (!PressurePockets.Ratings.available()) {
            return Optional.empty();
        }
        int surface = surfaceAbove(level, to);
        Weak weakest = null;
        for (BlockPos pos : BlockPos.betweenClosed(from, to)) {
            BlockState state = level.getBlockState(pos);
            if (state.isAir() || state.is(Blocks.WATER) || state.is(LeftBehind.TAG) || !touchesWater(level, pos)) {
                continue;
            }
            int rating = PressurePockets.Ratings.of(state);
            int depth = surface - pos.getY();
            if (rating < depth && (weakest == null || rating < weakest.rating())) {
                weakest = new Weak(pos.immutable(), state, rating, depth);
            }
        }
        return Optional.ofNullable(weakest);
    }

    private static boolean touchesWater(BlockGetter level, BlockPos pos) {
        for (Direction side : Direction.values()) {
            if (level.getFluidState(pos.relative(side)).is(Fluids.WATER)) {
                return true;
            }
        }
        return false;
    }

    /** The y of the sea surface above the top of the box: the last water block of the column over its middle. */
    private static int surfaceAbove(BlockGetter level, BlockPos to) {
        BlockPos.MutableBlockPos cursor = to.mutable();
        int top = to.getY();
        for (int i = 0; i < MAX_COLUMN && level.getFluidState(cursor.setY(top + 1)).is(Fluids.WATER); i++) {
            top++;
        }
        return top;
    }
}
