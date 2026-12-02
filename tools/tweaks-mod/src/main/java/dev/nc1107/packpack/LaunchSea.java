package dev.nc1107.packpack;

import net.minecraft.core.BlockPos;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.Blocks;
import net.minecraft.world.level.block.state.BlockState;

import java.util.HashMap;
import java.util.Map;

/**
 * The sea inside the launch box as it was before the helm took it out: the water the assembly must not carry along
 * and the plants that would come along as loose bits of ship. A launch whose assembly fails puts every cell back, so
 * the sub is as the player left her and the helm can try again.
 */
final class LaunchSea {
    private static final Block[] PLANTS = {Blocks.KELP, Blocks.KELP_PLANT, Blocks.SEAGRASS, Blocks.TALL_SEAGRASS};

    private final Map<BlockPos, BlockState> cells = new HashMap<>();

    private LaunchSea() {
    }

    /** The ids of the plants the launch clears, as the fill command names them. */
    static String[] plantIds() {
        String[] ids = new String[PLANTS.length];
        for (int i = 0; i < PLANTS.length; i++) {
            ids[i] = BuiltInRegistries.BLOCK.getKey(PLANTS[i]).toString();
        }
        return ids;
    }

    static LaunchSea of(ServerLevel level, BlockPos from, BlockPos to) {
        LaunchSea sea = new LaunchSea();
        for (BlockPos pos : BlockPos.betweenClosed(from, to)) {
            BlockState state = level.getBlockState(pos);
            if (state.is(Blocks.WATER) || isPlant(state)) {
                sea.cells.put(pos.immutable(), state);
            }
        }
        return sea;
    }

    private static boolean isPlant(BlockState state) {
        for (Block plant : PLANTS) {
            if (state.is(plant)) {
                return true;
            }
        }
        return false;
    }

    /** Puts back what the launch took out, in the cells it left empty. Returns how many it restored. */
    int restore(ServerLevel level) {
        int restored = 0;
        for (Map.Entry<BlockPos, BlockState> cell : cells.entrySet()) {
            if (level.getBlockState(cell.getKey()).isAir()) {
                level.setBlock(cell.getKey(), cell.getValue(), Block.UPDATE_CLIENTS);
                restored++;
            }
        }
        return restored;
    }
}
