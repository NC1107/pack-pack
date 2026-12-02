package dev.nc1107.packpack;

import com.mojang.logging.LogUtils;
import dev.ryanhcode.sable.api.sublevel.ServerSubLevelContainer;
import dev.ryanhcode.sable.api.sublevel.SubLevelContainer;
import dev.ryanhcode.sable.sublevel.ServerSubLevel;
import dev.ryanhcode.sable.sublevel.storage.SubLevelRemovalReason;
import net.minecraft.core.BlockPos;
import net.minecraft.nbt.CompoundTag;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.entity.BlockEntity;
import net.minecraft.world.level.block.state.BlockState;
import org.slf4j.Logger;

import java.util.HashMap;
import java.util.List;
import java.util.Map;

/**
 * The launch box as it was before the helm took anything out of it: every block with the data it holds. A launch whose
 * assembly fails puts all of it back, whatever the assembly managed to do first (nothing, or a ship with some of the
 * blocks already moved into it), so the sub is as the player left her and the helm can try again. The things
 * the assembly carries along with the blocks (item frames) come back when Sable removes the ship, which the failure
 * scenario in tools/e2e/scenarios/sub.py checks.
 */
final class LaunchSnapshot {
    private static final Logger LOGGER = LogUtils.getLogger();
    /** No neighbour updates and no drops: the blocks go back exactly as they were, not as their surroundings would have them. */
    private static final int QUIET = Block.UPDATE_CLIENTS | Block.UPDATE_KNOWN_SHAPE | Block.UPDATE_SUPPRESS_DROPS;

    private record Cell(BlockState state, CompoundTag data) {
    }

    private final Map<BlockPos, Cell> cells = new HashMap<>();

    private LaunchSnapshot() {
    }

    static LaunchSnapshot of(ServerLevel level, BlockPos from, BlockPos to) {
        LaunchSnapshot snapshot = new LaunchSnapshot();
        for (BlockPos pos : BlockPos.betweenClosed(from, to)) {
            BlockEntity entity = level.getBlockEntity(pos);
            CompoundTag data = entity == null ? null : entity.saveWithoutMetadata(level.registryAccess());
            snapshot.cells.put(pos.immutable(), new Cell(level.getBlockState(pos), data));
        }
        return snapshot;
    }

    /**
     * Undoes a launch that made no ship the helm can stand on: removes the ships it made, then puts back every block
     * that is not as it was. Returns how many it put back.
     */
    int restore(ServerLevel level, List<ServerSubLevel> made) {
        removeShips(level, made);
        int restored = 0;
        for (Map.Entry<BlockPos, Cell> cell : cells.entrySet()) {
            BlockPos pos = cell.getKey();
            if (level.getBlockState(pos) == cell.getValue().state()) {
                continue;
            }
            level.setBlock(pos, cell.getValue().state(), QUIET);
            BlockEntity entity = level.getBlockEntity(pos);
            if (entity != null && cell.getValue().data() != null) {
                entity.loadWithComponents(cell.getValue().data().copy(), level.registryAccess());
                entity.setChanged();
            }
            restored++;
        }
        return restored;
    }

    private static void removeShips(ServerLevel level, List<ServerSubLevel> made) {
        ServerSubLevelContainer container = SubLevelContainer.getContainer(level);
        for (ServerSubLevel ship : made) {
            try {
                container.removeSubLevel(ship, SubLevelRemovalReason.REMOVED);
            } catch (RuntimeException error) {
                LOGGER.error("The ship {} of a failed launch could not be removed", ship.getUniqueId(), error);
            }
        }
    }
}
