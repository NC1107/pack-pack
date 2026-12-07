package dev.nc1107.packpack;

import net.minecraft.core.BlockPos;

import java.util.ArrayList;
import java.util.Comparator;
import java.util.List;
import java.util.function.Predicate;

/**
 * How hard a ship hit something and what it costs the hull, as pure decisions. The sub cruises at about 4 m/s and
 * settles onto the floor under ballast at well under 2 m/s, so a hit has to be most of the way to full drive before
 * it cracks anything: docking, landing and scraping a ridge cost nothing.
 */
final class RamRule {
    /** Closing speeds below this crack nothing. */
    static final double SAFE_MPS = 2.5;
    /** Every step of closing speed above {@link #SAFE_MPS} cracks one more block around the impact point. */
    static final double STEP_MPS = 0.75;
    static final int MAX_CELLS = 5;
    /** A ram reaches Sable as a burst of hits over a few physics steps and bounces; it counts once in this window. */
    static final int COOLDOWN_TICKS = 20;
    /** Deep Seas' highest crack before a block gives way: its pressure cracks implode the block at the next level. */
    static final int LAST_CRACK = 3;
    private static final int SPREAD = 2;

    private RamRule() {
    }

    /** How many hull blocks a hit at this closing speed cracks, 0 for a bump. */
    static int cellsCracked(double speed) {
        double s = Math.abs(speed);
        if (!(s >= SAFE_MPS)) {
            return 0;
        }
        return (int) Math.min(MAX_CELLS, 1 + Math.floor((s - SAFE_MPS) / STEP_MPS));
    }

    static boolean coolingDown(long lastRamTick, long now) {
        return now - lastRamTick < COOLDOWN_TICKS;
    }

    /**
     * The blocks a hit cracks: the block that was hit, then the hull blocks nearest to it, at most {@code count}.
     * Ties go by position so the same hit always cracks the same blocks.
     */
    static List<BlockPos> impactCells(BlockPos hit, int count, Predicate<BlockPos> hull) {
        List<BlockPos> around = new ArrayList<>();
        for (BlockPos pos : BlockPos.betweenClosed(hit.offset(-SPREAD, -SPREAD, -SPREAD), hit.offset(SPREAD, SPREAD, SPREAD))) {
            if (!pos.equals(hit) && hull.test(pos)) {
                around.add(pos.immutable());
            }
        }
        around.sort(Comparator.<BlockPos>comparingInt(p -> p.distManhattan(hit))
                .thenComparingDouble(p -> p.distSqr(hit))
                .thenComparingInt(BlockPos::getY)
                .thenComparingInt(BlockPos::getX)
                .thenComparingInt(BlockPos::getZ));
        List<BlockPos> cells = new ArrayList<>();
        cells.add(hit.immutable());
        for (BlockPos pos : around) {
            if (cells.size() >= count) {
                break;
            }
            cells.add(pos);
        }
        return count <= 0 ? List.of() : cells;
    }

    /** Whether a block already at this crack level gives way when it is hit again instead of cracking further. */
    static boolean givesWay(int crackLevel) {
        return crackLevel >= LAST_CRACK;
    }
}
