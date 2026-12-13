package dev.nc1107.packpack;

import net.minecraft.core.BlockPos;

import java.util.HashSet;
import java.util.Set;

/** Where the fish traps of one level are, so a trap counts its neighbours from a short list and not from the blocks around it. */
final class TrapSet {
    private final Set<BlockPos> positions = new HashSet<>();

    void add(BlockPos pos) {
        positions.add(pos.immutable());
    }

    void remove(BlockPos pos) {
        positions.remove(pos);
    }

    boolean isEmpty() {
        return positions.isEmpty();
    }

    /** The other traps in the cube of side 2 * radius + 1 around a trap. */
    int neighbours(BlockPos centre, int radius) {
        int found = 0;
        for (BlockPos p : positions) {
            if (!p.equals(centre) && Math.abs(p.getX() - centre.getX()) <= radius
                    && Math.abs(p.getY() - centre.getY()) <= radius && Math.abs(p.getZ() - centre.getZ()) <= radius) {
                found++;
            }
        }
        return found;
    }
}
