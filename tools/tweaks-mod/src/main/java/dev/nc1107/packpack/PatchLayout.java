package dev.nc1107.packpack;

import java.util.ArrayList;
import java.util.List;
import net.minecraft.util.Mth;
import net.minecraft.util.RandomSource;
import net.minecraft.world.level.ChunkPos;
import net.minecraft.world.level.levelgen.structure.BoundingBox;

/** Where rich sediment patches go and how they are shaped: the part of {@link SedimentPatches} that needs no world. */
final class PatchLayout {
    /** Blocks from the world origin within which no structure patch is made: the start's floor stays plain. */
    static final int START_CLEARANCE = 64;
    /** Blocks a patch's centre lies outside its structure's footprint, at least and at most. */
    static final int MIN_OUTSIDE = 2;
    static final int MAX_OUTSIDE = 5;
    private static final long SALT = 0x5ed1e17L;
    private static final int MAX_DEPTH = 3;

    private PatchLayout() {
    }

    record Spot(int x, int z, long seed) {
    }

    static boolean nearStart(ChunkPos chunk) {
        return Math.abs(chunk.getMiddleBlockX()) < START_CLEARANCE && Math.abs(chunk.getMiddleBlockZ()) < START_CLEARANCE;
    }

    /**
     * Where a structure's patches go, from the structure's own box alone, so every chunk that reaches the structure
     * works out the same spots and each places the ones inside it.
     */
    static List<Spot> spots(BoundingBox box, int min, int max) {
        RandomSource random = RandomSource.create(Mth.getSeed(box.minX(), box.minY(), box.minZ()) ^ SALT);
        int count = min + (max > min ? random.nextInt(max - min + 1) : 0);
        List<Spot> spots = new ArrayList<>();
        for (int i = 0; i < count; i++) {
            int[] at = outsideFootprint(box, random);
            spots.add(new Spot(at[0], at[1], random.nextLong()));
        }
        return spots;
    }

    /** A point just outside the box's footprint, on a random side. */
    static int[] outsideFootprint(BoundingBox box, RandomSource random) {
        int away = random.nextIntBetweenInclusive(MIN_OUTSIDE, MAX_OUTSIDE);
        int alongX = random.nextIntBetweenInclusive(box.minX(), box.maxX());
        int alongZ = random.nextIntBetweenInclusive(box.minZ(), box.maxZ());
        return switch (random.nextInt(4)) {
            case 0 -> new int[]{box.minX() - away, alongZ};
            case 1 -> new int[]{box.maxX() + away, alongZ};
            case 2 -> new int[]{alongX, box.minZ() - away};
            default -> new int[]{alongX, box.maxZ() + away};
        };
    }

    /** The offsets from a patch's centre that become sediment: a rough disc, its edge a little ragged. */
    static List<int[]> shape(int radius, RandomSource random) {
        List<int[]> cells = new ArrayList<>();
        for (int dx = -radius; dx <= radius; dx++) {
            for (int dz = -radius; dz <= radius; dz++) {
                int d2 = dx * dx + dz * dz;
                boolean centre = d2 <= 1;
                if (d2 <= radius * radius + 1 && (centre || random.nextFloat() < 0.75f)) {
                    cells.add(new int[]{dx, dz});
                }
            }
        }
        return cells;
    }

    static int depthAt(int dx, int dz, RandomSource random) {
        return 1 + random.nextInt(dx * dx + dz * dz <= 1 ? MAX_DEPTH : MAX_DEPTH - 1);
    }
}
