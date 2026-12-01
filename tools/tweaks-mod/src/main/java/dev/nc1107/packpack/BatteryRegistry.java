package dev.nc1107.packpack;

import net.minecraft.core.BlockPos;

import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Set;

/**
 * Where the relic batteries of one level are, so a thruster asks a short list instead of scanning
 * the blocks around it. It is plain data: {@link BatteryTracking} keeps it current from block
 * placement and removal, the ship assembly and chunk loads.
 */
final class BatteryRegistry {
    private final Set<BlockPos> positions = new HashSet<>();

    void add(BlockPos pos) {
        positions.add(pos.immutable());
    }

    void remove(BlockPos pos) {
        positions.remove(pos);
    }

    /** Forgets every battery of a chunk, which is unloading or about to be read again. */
    void removeChunk(int chunkX, int chunkZ) {
        positions.removeIf(p -> (p.getX() >> 4) == chunkX && (p.getZ() >> 4) == chunkZ);
    }

    /** The batteries at most reach blocks from a point. */
    List<BlockPos> within(BlockPos centre, int reach) {
        double limit = (double) reach * reach;
        List<BlockPos> found = new ArrayList<>();
        for (BlockPos p : positions) {
            if (p.distSqr(centre) <= limit) {
                found.add(p);
            }
        }
        return found;
    }

    int size() {
        return positions.size();
    }
}
