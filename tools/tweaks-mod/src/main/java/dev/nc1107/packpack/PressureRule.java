package dev.nc1107.packpack;

import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Set;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;

/**
 * Walls must be rated: a bubble of air in the open sea only stands while everything between it and the water is
 * rated for the depth. The rule floods the dry cells connected to a breathing player's eye, and finds the blocks of
 * that pocket, its walls and any air-holding block inside it (a door), that are rated for less than the pressure where
 * they sit. Those that touch the sea break, and the pocket floods when weak material reaches the sea at all, which
 * is also how a burrow under the floor caves in.
 */
final class PressureRule {

    /** The fill stops growing here, so a hall is judged by the walls nearest the player, not by all of them. */
    static final int POCKET_CAP = 256;
    /** How many blocks of weak material still count as the sea's reach: a burrow shallower than this under the floor. */
    static final int SEA_REACH = 8;
    private static final int SKIN_CAP = 8192;

    private PressureRule() {
    }

    /** What the rule needs to know about the world, one cell at a time. */
    interface Cells {
        /** No fluid in the cell and the block is not a full cube: air, a torch, an open door. */
        boolean dry(BlockPos pos);

        boolean air(BlockPos pos);

        boolean water(BlockPos pos);

        /**
         * Water that is the open sea: a column of it, not a farm's channel or a pond in a sealed room, so a base's own
         * water never counts as the sea pressing on its walls.
         */
        boolean sea(BlockPos pos);

        /** Metres of water the block is rated for. */
        int rating(BlockPos pos);

        /** A dome's glass or airlock: a pocket that touches one is the dome's, whatever its tube is built from. */
        boolean dome(BlockPos pos);
    }

    /**
     * What to do to a pocket: {@code flood} says the sea gets in, {@code breaks} are the wall blocks and air-holding
     * blocks that touch the water and give way, and the pocket's cells are the ones to fill.
     */
    record Verdict(boolean enclosed, Set<BlockPos> pocket, List<BlockPos> breaks, boolean flood) {
        static final Verdict OPEN = new Verdict(false, Set.of(), List.of(), false);
        static final Verdict LEFT_ALONE = new Verdict(true, Set.of(), List.of(), false);
    }

    static int depthAt(int seaLevel, BlockPos pos) {
        return seaLevel - pos.getY();
    }

    static Verdict check(Cells world, BlockPos eye, int seaLevel, int cap) {
        if (!world.dry(eye) || eye.getY() >= seaLevel) {
            return Verdict.OPEN;
        }
        Set<BlockPos> pocket = new HashSet<>();
        ArrayDeque<BlockPos> queue = new ArrayDeque<>();
        pocket.add(eye);
        queue.add(eye);
        Set<BlockPos> candidates = new HashSet<>();
        Set<BlockPos> walls = new HashSet<>();
        boolean capped = false;
        while (!queue.isEmpty()) {
            BlockPos cell = queue.poll();
            if (!world.air(cell)) {
                candidates.add(cell);
            }
            for (Direction side : Direction.values()) {
                BlockPos next = cell.relative(side);
                if (pocket.contains(next)) {
                    continue;
                }
                if (world.dry(next)) {
                    if (next.getY() >= seaLevel) {
                        return Verdict.OPEN;
                    }
                    if (pocket.size() >= cap) {
                        capped = true;
                    } else {
                        pocket.add(next);
                        queue.add(next);
                    }
                } else if (!world.water(next)) {
                    walls.add(next);
                }
            }
        }
        for (BlockPos block : pocket) {
            if (world.dome(block)) {
                return Verdict.LEFT_ALONE;
            }
        }
        for (BlockPos block : walls) {
            if (world.dome(block)) {
                return Verdict.LEFT_ALONE;
            }
        }
        candidates.addAll(walls);
        List<BlockPos> breaks = new ArrayList<>();
        for (BlockPos block : candidates) {
            if (weak(world, seaLevel, block) && touchesSea(world, block)) {
                breaks.add(block);
            }
        }
        breaks.sort(null);
        if (capped) {
            return new Verdict(true, Set.of(), breaks, !breaks.isEmpty());
        }
        boolean exposed = !breaks.isEmpty() || reachesWater(world, seaLevel, walls);
        return new Verdict(true, pocket, breaks, exposed);
    }

    private static boolean weak(Cells world, int seaLevel, BlockPos block) {
        return world.rating(block) < depthAt(seaLevel, block);
    }

    /** Whether weak material runs from a weak wall to the sea within {@link #SEA_REACH} blocks: a burrow under the floor. */
    private static boolean reachesWater(Cells world, int seaLevel, Set<BlockPos> walls) {
        Set<BlockPos> seen = new HashSet<>();
        ArrayDeque<BlockPos> frontier = new ArrayDeque<>();
        for (BlockPos wall : walls) {
            if (weak(world, seaLevel, wall)) {
                seen.add(wall);
                frontier.add(wall);
            }
        }
        for (int layer = 0; layer < SEA_REACH && !frontier.isEmpty(); layer++) {
            ArrayDeque<BlockPos> next = new ArrayDeque<>();
            for (BlockPos block : frontier) {
                if (touchesSea(world, block)) {
                    return true;
                }
                for (Direction side : Direction.values()) {
                    BlockPos beyond = block.relative(side);
                    if (!world.dry(beyond) && !world.water(beyond) && weak(world, seaLevel, beyond)
                            && seen.size() < SKIN_CAP && seen.add(beyond)) {
                        next.add(beyond);
                    }
                }
            }
            frontier = next;
        }
        return false;
    }

    static boolean inSeaColumn(Cells world, BlockPos pos, int depth) {
        return world.water(pos) && (waterRun(world, pos, Direction.UP, depth) || waterRun(world, pos, Direction.DOWN, depth));
    }

    private static boolean waterRun(Cells world, BlockPos pos, Direction way, int length) {
        for (int step = 1; step <= length; step++) {
            if (!world.water(pos.relative(way, step))) {
                return false;
            }
        }
        return true;
    }

    private static boolean touchesSea(Cells world, BlockPos pos) {
        for (Direction side : Direction.values()) {
            if (world.sea(pos.relative(side))) {
                return true;
            }
        }
        return false;
    }
}
