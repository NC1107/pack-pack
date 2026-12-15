package dev.nc1107.packpack;

import net.minecraft.core.BlockPos;
import net.minecraft.core.registries.Registries;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.tags.TagKey;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.Blocks;
import net.minecraft.world.level.block.state.BlockState;

import java.util.HashMap;
import java.util.HashSet;
import java.util.Map;
import java.util.Set;

/**
 * The sediment and sea plants of the sea floor the crash moved, which share the launch box with the hull: Sable would
 * assemble them into the ship as loose bits of it. They are lifted out of the box for the assembly and put back where they
 * were afterwards, so the sub leaves a scar shaped like her hull in the floor and not a rectangular pit. The scar is one
 * block wider than her real blocks all round (whatever has been added to her too), because a hull that fits its mould
 * to the block catches on the crater wall at the first lean as she lifts.
 */
final class LeftBehind {
    static final TagKey<Block> TAG = TagKey.create(Registries.BLOCK, ResourceLocation.fromNamespaceAndPath(PackPackTweaks.MOD_ID, "left_behind"));
    /** No neighbour updates and no drops: sand does not fall into the gap and kelp does not break while it is out. */
    private static final int QUIET = Block.UPDATE_CLIENTS | Block.UPDATE_KNOWN_SHAPE | Block.UPDATE_SUPPRESS_DROPS;

    private final Map<BlockPos, BlockState> cells = new HashMap<>();
    private final Set<BlockPos> hull = new HashSet<>();

    private LeftBehind() {
    }

    static LeftBehind lift(ServerLevel level, BlockPos from, BlockPos to) {
        LeftBehind lifted = new LeftBehind();
        for (BlockPos pos : BlockPos.betweenClosed(from, to)) {
            BlockState state = level.getBlockState(pos);
            if (state.is(TAG)) {
                lifted.cells.put(pos.immutable(), state);
                level.setBlock(pos, Blocks.AIR.defaultBlockState(), QUIET);
            } else if (!state.isAir() && !state.is(Blocks.WATER)) {
                lifted.hull.add(pos.immutable());
            }
        }
        return lifted;
    }

    private boolean besideHull(BlockPos pos) {
        for (int dx = -1; dx <= 1; dx++) {
            for (int dz = -1; dz <= 1; dz++) {
                if (hull.contains(pos.offset(dx, 0, dz))) {
                    return true;
                }
            }
        }
        return false;
    }

    /** Puts each block back where the launch has left water or air, but not within a block of her sides; the ship took nothing else that was theirs. */
    int putBack(ServerLevel level) {
        int put = 0;
        for (Map.Entry<BlockPos, BlockState> cell : cells.entrySet()) {
            if (besideHull(cell.getKey())) {
                continue;
            }
            BlockState now = level.getBlockState(cell.getKey());
            if (now.isAir() || now.is(Blocks.WATER)) {
                level.setBlock(cell.getKey(), cell.getValue(), QUIET);
                put++;
            }
        }
        return put;
    }
}
