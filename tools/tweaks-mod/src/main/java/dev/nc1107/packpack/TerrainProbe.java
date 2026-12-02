package dev.nc1107.packpack;

import net.minecraft.core.BlockPos;
import net.minecraft.server.level.ServerLevel;

import java.util.HashMap;
import java.util.HashSet;
import java.util.Map;
import java.util.Set;

/**
 * Where the sea floor is, from the loaded world only. The scans work on a {@link Column} so the
 * logic is testable without a level, and never ask a chunk that is not loaded: reading one would
 * make the server load or generate it in the middle of a tick.
 */
public final class TerrainProbe {
    public static final int NO_FLOOR = Integer.MIN_VALUE;
    /** The surface of a column with no floor at all: lower than any keel. */
    public static final double NO_SURFACE = -1.0e9;
    /** How long a floor reading is reused. The floor does not move; a ship does, so readings are kept by column. */
    static final int CACHE_TICKS = 100;
    private static final int CACHE_LIMIT = 50_000;
    private static final double RAY_STEP = 0.5;

    /** A view of the world's blocks by column. */
    public interface Column {
        boolean loaded(int x, int z);

        /** True when the block stops a moving body: what the sea floor and the walls of a canyon are made of. */
        boolean solid(int x, int y, int z);
    }

    /** The y of the highest solid block found, or {@link #NO_FLOOR}; unloaded when the column could not be read. */
    public record Floor(int y, boolean unloaded) {
        public boolean found() {
            return y != NO_FLOOR;
        }
    }

    public record Ahead(int floorY, double distance, boolean unloaded) {
    }

    /** How far a ray travelled before a solid block; distance is infinite when it travelled free. */
    public record Hit(double distance, boolean unloaded) {
        public boolean blocked() {
            return Double.isFinite(distance);
        }
    }

    private record Reading(long tick, int fromY, int minY, int topY, int floorY) {

        /** Whether this scan answers a scan from fromY down to minY: it started at or above fromY, and it either
         *  found a floor at or below fromY and at or above minY, or found none all the way down to minY or deeper.
         *  A floor above the start came from climbing a wall the scan started inside, which only a scan from that
         *  same start and ceiling repeats: from a lower start the climb may end elsewhere. */
        boolean answers(int fromY, int minY, int topY) {
            if (this.topY != topY) {
                return false;
            }
            if (floorY != NO_FLOOR && floorY > this.fromY) {
                return this.fromY == fromY && fromY >= minY;
            }
            if (this.fromY < fromY) {
                return false;
            }
            return floorY == NO_FLOOR ? this.minY <= minY : floorY <= fromY && floorY >= minY;
        }
    }

    private final Column column;
    private final int topY;
    private final Map<Long, Reading> readings = new HashMap<>();

    /** topY is the highest y a scan that starts inside a wall climbs to: the sea surface, above which nothing is ground. */
    public TerrainProbe(Column column, int topY) {
        this.column = column;
        this.topY = topY;
    }

    public static Column columnOf(ServerLevel level) {
        BlockPos.MutableBlockPos pos = new BlockPos.MutableBlockPos();
        return new Column() {
            @Override
            public boolean loaded(int x, int z) {
                return level.hasChunkAt(x, z);
            }

            // Not blocksMotion(): small shapes like Hybrid Aquatic's tube sponge fail its size test, yet Sable
            // collides the hull with any collision box, so the floor is whatever has one.
            @Override
            public boolean solid(int x, int y, int z) {
                pos.set(x, y, z);
                return !level.getBlockState(pos).getCollisionShape(level, pos).isEmpty();
            }
        };
    }

    public Column column() {
        return column;
    }

    /** {@link #floorTop(Column, int, int, int, int, int)} with the answer kept for {@link #CACHE_TICKS}. */
    public Floor floorTop(int x, int z, int fromY, int minY, long tick) {
        long key = ((long) x << 32) ^ (z & 0xffffffffL);
        Reading kept = readings.get(key);
        if (kept != null && tick - kept.tick() < CACHE_TICKS && kept.answers(fromY, minY, topY)) {
            return new Floor(kept.floorY(), false);
        }
        Floor floor = floorTop(column, x, z, fromY, minY, topY);
        if (!floor.unloaded()) {
            if (readings.size() >= CACHE_LIMIT) {
                readings.values().removeIf(r -> tick - r.tick() >= CACHE_TICKS);
                if (readings.size() >= CACHE_LIMIT) {
                    readings.clear();
                }
            }
            readings.put(key, new Reading(tick, fromY, minY, topY, floor.y()));
        }
        return floor;
    }

    /**
     * The top of the highest solid run at or below fromY. A scan that starts inside a wall (a dome shell, a cliff face)
     * climbs it to the first open block, no higher than topY: the column's surface is the wall's top, as the oracle's
     * heightfield reads it, and not whatever solid block lies just below the start.
     */
    public static Floor floorTop(Column column, int x, int z, int fromY, int minY, int topY) {
        if (!column.loaded(x, z)) {
            return new Floor(NO_FLOOR, true);
        }
        if (fromY >= minY && column.solid(x, fromY, z)) {
            int y = fromY;
            while (y < topY && column.solid(x, y + 1, z)) {
                y++;
            }
            return new Floor(y, false);
        }
        for (int y = fromY - 1; y >= minY; y--) {
            if (column.solid(x, y, z)) {
                return new Floor(y, false);
            }
        }
        return new Floor(NO_FLOOR, false);
    }

    /**
     * The highest floor in a band ahead: columns spread across the beam, every step along the
     * direction up to length. The origin counts too, so a ship that is already over a ridge sees it.
     */
    public static Ahead floorMaxAhead(Column column, double ox, double oz, double dx, double dz, double length, double step,
                                      int columns, double beam, int fromY, int minY, int topY) {
        double norm = Math.hypot(dx, dz);
        if (norm < 1e-9) {
            return new Ahead(NO_FLOOR, 0, false);
        }
        dx /= norm;
        dz /= norm;
        int best = NO_FLOOR;
        double bestDistance = 0;
        boolean unloaded = false;
        Set<Long> seen = new HashSet<>();
        for (double d = 0; d <= length + 1e-9; d += step) {
            for (int k = 0; k < columns; k++) {
                double across = columns == 1 ? 0 : (k - (columns - 1) / 2.0) * beam / (columns - 1);
                int x = (int) Math.floor(ox + dx * d - dz * across);
                int z = (int) Math.floor(oz + dz * d + dx * across);
                if (!seen.add(((long) x << 32) ^ (z & 0xffffffffL))) {
                    continue;
                }
                Floor floor = floorTop(column, x, z, fromY, minY, topY);
                unloaded |= floor.unloaded();
                if (floor.found() && floor.y() > best) {
                    best = floor.y();
                    bestDistance = d;
                }
            }
        }
        return new Ahead(best, bestDistance, unloaded);
    }

    /**
     * The highest floor surface (a block's top face, floor y + 1) across the beam at each of the distances along the
     * direction, which the governor's climb budget weighs one by one. A distance where any column across the beam is
     * not loaded reads NaN; where there is no floor at all, a very low surface.
     */
    public static double[] surfaceProfile(Column column, double ox, double oz, double dx, double dz, double[] distances,
                                          int columns, double beam, int fromY, int minY, int topY) {
        double norm = Math.hypot(dx, dz);
        double[] out = new double[distances.length];
        if (norm < 1e-9) {
            java.util.Arrays.fill(out, NO_SURFACE);
            return out;
        }
        dx /= norm;
        dz /= norm;
        for (int i = 0; i < distances.length; i++) {
            double best = NO_SURFACE;
            boolean unloaded = false;
            for (int k = 0; k < columns && !unloaded; k++) {
                double across = columns == 1 ? 0 : (k - (columns - 1) / 2.0) * beam / (columns - 1);
                int x = (int) Math.floor(ox + dx * distances[i] - dz * across);
                int z = (int) Math.floor(oz + dz * distances[i] + dx * across);
                Floor floor = floorTop(column, x, z, fromY, minY, topY);
                unloaded = floor.unloaded();
                if (floor.found()) {
                    best = Math.max(best, floor.y() + 1.0);
                }
            }
            out[i] = unloaded ? Double.NaN : best;
        }
        return out;
    }

    /** Marches a horizontal ray at height y and reports where it first meets a solid block. */
    public static Hit rayDistance(Column column, double ox, double y, double oz, double dx, double dz, double max) {
        double norm = Math.hypot(dx, dz);
        if (norm < 1e-9) {
            return new Hit(Double.POSITIVE_INFINITY, false);
        }
        dx /= norm;
        dz /= norm;
        int by = (int) Math.floor(y);
        for (double d = 0; d <= max; d += RAY_STEP) {
            int x = (int) Math.floor(ox + dx * d);
            int z = (int) Math.floor(oz + dz * d);
            if (!column.loaded(x, z)) {
                return new Hit(Double.POSITIVE_INFINITY, true);
            }
            if (column.solid(x, by, z)) {
                return new Hit(d, false);
            }
        }
        return new Hit(Double.POSITIVE_INFINITY, false);
    }
}
