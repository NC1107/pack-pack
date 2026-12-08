package dev.nc1107.packpack;

import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;

/**
 * Where each block of a wreck template goes on a sea floor that is not flat. A template's y is a height above the floor
 * ({@link #REST} stands on it, lower cells are pressed into it), and the template is laid column by column, so a hull
 * that lands across a slope bends with it instead of being cut into the slope or left hanging over it.
 *
 * <p>The columns a piece of the wreck covers (hull sections and loose plates, told apart by the gaps between them) are
 * laid on that piece's floor smoothed over a few columns, so a bump does not tear the hull apart. Where the smoothed
 * floor is above the real one, the gap under the hull is filled with the floor's own block; where it is below, the
 * hull is pressed into the floor, and any hollow under it (the gaps of a coral reef) is filled down to solid ground. Nothing around the wreck is touched. The barrel's column is laid on its own floor, so
 * the barrel always stands on the ground with open water over it.
 */
public final class WreckLayout {
    /** The template height of a cell that stands on the floor. */
    public static final int REST = 2;
    /** How many columns either way the floor under a piece is averaged over. */
    static final int SMOOTHING = 2;

    public record Cell(int x, int y, int z) {
    }

    /** The y of the highest block of a column that a hull rests on, and whether a block of it holds a hull up. */
    public interface Floor {
        int top(int x, int z);

        default boolean solid(int x, int y, int z) {
            return y <= top(x, z);
        }
    }

    /** How far under a hull pressed into a porous floor (a reef, a ruin) the gaps are filled down to the ground. */
    static final int GAP_DEPTH = 16;

    /**
     * blocks maps a world cell to the index of the template cell placed there; fills maps a world cell under the hull
     * to the floor cell whose block it copies.
     */
    public record Plan(Map<Cell, Integer> blocks, Map<Cell, Cell> fills) {
    }

    private WreckLayout() {
    }

    /** Lays the template cells with their minimum corner over (originX, originZ); exact is the barrel's index. */
    public static Plan plan(List<Cell> cells, int originX, int originZ, Floor floor, int exact) {
        Map<Long, List<Integer>> columns = new LinkedHashMap<>();
        for (int i = 0; i < cells.size(); i++) {
            columns.computeIfAbsent(key(cells.get(i).x(), cells.get(i).z()), k -> new ArrayList<>()).add(i);
        }
        Map<Long, Integer> tops = new HashMap<>();
        for (long column : columns.keySet()) {
            tops.put(column, floor.top(originX + x(column), originZ + z(column)));
        }
        Map<Long, Integer> pieces = pieces(columns.keySet());
        long exactColumn = exact >= 0 ? key(cells.get(exact).x(), cells.get(exact).z()) : Long.MIN_VALUE;

        Map<Cell, Integer> blocks = new LinkedHashMap<>();
        Map<Cell, Cell> fills = new LinkedHashMap<>();
        for (Map.Entry<Long, List<Integer>> entry : columns.entrySet()) {
            long column = entry.getKey();
            int cx = x(column);
            int cz = z(column);
            int top = tops.get(column);
            int base = column == exactColumn ? top : smoothed(column, tops, pieces, exactColumn);
            int lowest = Integer.MAX_VALUE;
            for (int index : entry.getValue()) {
                Cell cell = cells.get(index);
                lowest = Math.min(lowest, cell.y());
                blocks.put(new Cell(originX + cx, base + 1 + cell.y() - REST, originZ + cz), index);
            }
            if (lowest <= REST) {
                int wx = originX + cx;
                int wz = originZ + cz;
                int bottom = base + 1 + lowest - REST;
                int ground = Math.min(top, bottom - 1);
                while (ground > bottom - 1 - GAP_DEPTH && !floor.solid(wx, ground, wz)) {
                    ground--;
                }
                if (floor.solid(wx, ground, wz)) {
                    Cell source = new Cell(wx, ground, wz);
                    for (int y = ground + 1; y < bottom; y++) {
                        fills.put(new Cell(wx, y, wz), source);
                    }
                }
            }
        }
        return new Plan(blocks, fills);
    }

    private static int smoothed(long column, Map<Long, Integer> tops, Map<Long, Integer> pieces, long skip) {
        int piece = pieces.get(column);
        long sum = 0;
        int count = 0;
        for (int dx = -SMOOTHING; dx <= SMOOTHING; dx++) {
            for (int dz = -SMOOTHING; dz <= SMOOTHING; dz++) {
                long near = key(x(column) + dx, z(column) + dz);
                Integer top = tops.get(near);
                if (top != null && near != skip && pieces.get(near) == piece) {
                    sum += top;
                    count++;
                }
            }
        }
        return (int) Math.round((double) sum / count);
    }

    /** The piece each column belongs to: columns touching side by side are one piece. */
    static Map<Long, Integer> pieces(Iterable<Long> columns) {
        Set<Long> all = new HashSet<>();
        columns.forEach(all::add);
        Map<Long, Integer> piece = new HashMap<>();
        int next = 0;
        for (long start : columns) {
            if (piece.containsKey(start)) {
                continue;
            }
            ArrayDeque<Long> queue = new ArrayDeque<>();
            queue.add(start);
            piece.put(start, next);
            while (!queue.isEmpty()) {
                long column = queue.poll();
                for (int[] d : new int[][] {{1, 0}, {-1, 0}, {0, 1}, {0, -1}}) {
                    long near = key(x(column) + d[0], z(column) + d[1]);
                    if (all.contains(near) && !piece.containsKey(near)) {
                        piece.put(near, next);
                        queue.add(near);
                    }
                }
            }
            next++;
        }
        return piece;
    }

    static long key(int x, int z) {
        return ((long) x << 32) ^ (z & 0xffffffffL);
    }

    static int x(long key) {
        return (int) (key >> 32);
    }

    static int z(long key) {
        return (int) key;
    }
}
