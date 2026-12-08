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
public final class RamRule {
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
    /**
     * The share of a block's depth rating each crack level takes. Relic plating (400 m) at its last crack holds 220 m:
     * still the 200 m floor of the start, not the trenches, so a cracked sub is safe where she was hit and must be
     * mended before she goes deeper.
     */
    static final double RATING_LOST_PER_CRACK = 0.15;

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

    /**
     * Whether a block is cracked as far as a ram takes it. A ram never breaks a plate (a hole at the start sub's depth
     * floods her and Deep Seas implodes her within seconds), so a block at its last crack takes no more from a ram.
     */
    static boolean crackedThrough(int crackLevel) {
        return crackLevel >= LAST_CRACK;
    }

    /** The depth in metres a block rated for {@code ratedDepth} still holds at this crack level. */
    public static int crackedRating(int ratedDepth, int crackLevel) {
        int level = Math.clamp(crackLevel, 0, LAST_CRACK);
        return Math.max(1, (int) Math.round(ratedDepth * (1 - RATING_LOST_PER_CRACK * level)));
    }
}
