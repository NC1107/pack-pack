package dev.nc1107.packpack;

import java.util.ArrayList;
import java.util.List;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.world.level.BlockGetter;
import net.minecraft.world.level.block.DoorBlock;
import net.minecraft.world.level.block.TrapDoorBlock;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.block.state.properties.BlockStateProperties;
import net.minecraft.world.level.block.state.properties.DoubleBlockHalf;
import net.minecraft.world.level.material.Fluids;

/** The doors and hatches of a hull that stand open onto the sea: an open one with sea water against either half. */
final class HullOpenings {
    private HullOpenings() {
    }

    /** Every open door (by its lower half) and trapdoor in the box that touches sea water, in the box's order. */
    static List<BlockPos> openToSea(BlockGetter level, BlockPos from, BlockPos to) {
        List<BlockPos> open = new ArrayList<>();
        for (BlockPos pos : BlockPos.betweenClosed(from, to)) {
            BlockState state = level.getBlockState(pos);
            if (!isOpening(state) || !state.getValue(BlockStateProperties.OPEN)) {
                continue;
            }
            if (state.hasProperty(BlockStateProperties.DOUBLE_BLOCK_HALF)) {
                if (state.getValue(BlockStateProperties.DOUBLE_BLOCK_HALF) == DoubleBlockHalf.UPPER) {
                    continue;
                }
                if (touchesSea(level, pos) || touchesSea(level, pos.above())) {
                    open.add(pos.immutable());
                }
            } else if (touchesSea(level, pos)) {
                open.add(pos.immutable());
            }
        }
        return open;
    }

    static boolean isOpening(BlockState state) {
        return state.getBlock() instanceof DoorBlock || state.getBlock() instanceof TrapDoorBlock;
    }

    private static boolean touchesSea(BlockGetter level, BlockPos pos) {
        if (level.getFluidState(pos).is(Fluids.WATER)) {
            return true;
        }
        for (Direction side : Direction.values()) {
            if (level.getFluidState(pos.relative(side)).is(Fluids.WATER)) {
                return true;
            }
        }
        return false;
    }
}
