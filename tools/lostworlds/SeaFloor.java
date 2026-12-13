package mcjty.lostworlds.worldgen;

import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.util.Mth;
import net.minecraft.world.level.chunk.ChunkAccess;
import net.minecraft.world.level.block.Blocks;
import net.minecraft.world.level.block.GlowLichenBlock;
import net.minecraft.world.level.block.state.properties.BlockStateProperties;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.levelgen.synth.ImprovedNoise;
import net.minecraft.world.level.levelgen.XoroshiroRandomSource;

/**
 * Height of the sea floor outside Lost Cities domes: broad plates, mid ocean ridges, trenches,
 * seamounts and a little fine relief. A pure function of block x and z, so chunks never
 * disagree at their borders and structure placement can ask for it before a chunk exists.
 *
 * The floor is flat around every 512 block step offset by 128 (a superset of the dome grid) and around
 * the world origin, where players start. Every dome stands on the flat bottom of a basin (DOME_FLOOR, wider than the
 * dome), which is past what the pack's diving suit survives, and the bottom rises on all sides to the plain through a
 * long smooth slope. A walker meets the suit's limit on that slope, a long way short of the glass, so the dome is
 * reached by diving a sub in.
 * <p>
 * Between the domes lie the vent chambers and the ravines that join them: a round chamber in the middle of every four domes
 * except near the start, and from each a ravine to the next, 200 blocks deep, floors flat at RAVINE_FLOOR. Layers has the
 * arithmetic (ravineProfile), which the tweaks mod's VentLayout and the patched Lost Cities have the same copy of.
 */
public final class SeaFloor {
    public static final int BASE = Layers.BASE;
    public static final int MIN = Layers.MIN;
    public static final int MAX = Layers.MAX;
    /** The y of the first water block over a basin's bottom, which is also the domes' ground level. */
    public static final int DOME_FLOOR = Layers.DOME_FLOOR;
    public static final int SAND_DEPTH = Layers.SAND_DEPTH;

    /** The y of the first water block over the bottom of every vent chamber and ravine. */
    public static final int RAVINE_FLOOR = Layers.RAVINE_FLOOR_Y;

    private static final double GRID = Layers.PLAIN_FLAT_GRID;
    private static final double GRID_OFFSET = Layers.PLAIN_FLAT_OFFSET;
    private static final double DOME_FLAT = Layers.DOME_FLAT;
    private static final double DOME_BLEND = Layers.DOME_BLEND;
    private static final double SPAWN_FLAT = Layers.SPAWN_FLAT;
    private static final double SPAWN_BLEND = Layers.SPAWN_BLEND;

    private static final double DOME_GRID = Layers.DOME_GRID;
    private static final double DOME_X = Layers.DOME_X;
    private static final double DOME_Z = Layers.DOME_Z;
    /** Lost Cities builds no dome within this many blocks of the origin (citySpawnDistance1), so no basin either. */
    private static final double DOME_FREE_RADIUS = Layers.DOME_FREE_RADIUS;
    private static final double BASIN_FLOOR_RADIUS = Layers.BASIN_FLOOR_RADIUS;
    private static final double BASIN_RIM_RADIUS = Layers.BASIN_RIM_RADIUS;
    /** Plain relief only comes back past the rim, so the slope into a basin is one smooth ramp. */
    private static final double BASIN_RELIEF_RADIUS = Layers.BASIN_RELIEF_RADIUS;

    private static final ImprovedNoise PLATE = noise(11);
    private static final ImprovedNoise RIDGE = noise(12);
    private static final ImprovedNoise RIDGE_MASK = noise(13);
    private static final ImprovedNoise TRENCH = noise(14);
    private static final ImprovedNoise MOUNT = noise(15);
    private static final ImprovedNoise DETAIL = noise(16);
    private static final ImprovedNoise HILL = noise(19);
    private static final ImprovedNoise WARP_X = noise(17);
    private static final ImprovedNoise WARP_Z = noise(18);
    private static final ImprovedNoise VEIN = noise(20);
    private static final ImprovedNoise VEIN_KIND = noise(21);

    /** A column is rock rather than sand once the ravine has taken more than half a block off the floor over a plain this deep. */
    private static final double ROCK_BELOW_PROFILE = 0.997;
    private static final BlockState[] STRATA = {
        Blocks.STONE.defaultBlockState(), Blocks.BASALT.defaultBlockState(), Blocks.DEEPSLATE.defaultBlockState(),
        Blocks.TUFF.defaultBlockState(), Blocks.STONE.defaultBlockState(), Blocks.DEEPSLATE.defaultBlockState(),
    };
    private static final BlockState OCHRE = Blocks.OCHRE_FROGLIGHT.defaultBlockState();
    private static final BlockState PEARLESCENT = Blocks.PEARLESCENT_FROGLIGHT.defaultBlockState();
    private static final BlockState VERDANT = Blocks.VERDANT_FROGLIGHT.defaultBlockState();
    private static final BlockState MAGMA = Blocks.MAGMA_BLOCK.defaultBlockState();
    private static final BlockState LICHEN = Blocks.GLOW_LICHEN.defaultBlockState()
            .setValue(GlowLichenBlock.getFaceProperty(Direction.DOWN), true).setValue(BlockStateProperties.WATERLOGGED, true);
    /** A vein is where the vein noise is within this of zero; its share of the blocks it is sampled over is about this times 2.85, whatever the noise's scale. */
    private static final double VEIN_BAND_PER_SHARE = 1.0 / 2.85;
    /** The ring of warm floor round a vent field reaches this far past the chamber's flat floor, up the foot of its wall. */
    private static final int FLOOR_WARMTH_PAST_FLAT = 14;
    private static final double VEIN_SCALE_XZ = 22.0;
    private static final double VEIN_SCALE_Y = 11.0;
    private static final double KIND_SCALE = 50.0;
    private static final double PEARLESCENT_ABOVE = 0.3;
    private static final double VERDANT_BELOW = -0.45;
    private static final ThreadLocal<RockChunk> ROCK = ThreadLocal.withInitial(RockChunk::new);

    /**
     * Which columns of the chunk that was asked about last are rock and where the water starts over each, with a block's
     * ring of neighbours, since a block is only lit if water touches it: a chunk's blocks are asked one after another.
     */
    private static final class RockChunk {
        private static final int SIDE = 18;
        private int chunkX = Integer.MIN_VALUE;
        private int chunkZ;
        private boolean any;
        private final boolean[] rock = new boolean[256];
        private final int[] ground = new int[SIDE * SIDE];

        private void load(int x, int z) {
            chunkX = x >> 4;
            chunkZ = z >> 4;
            any = Layers.nearRavine(chunkX * 16 + 8, chunkZ * 16 + 8, 12);
            if (!any) {
                return;
            }
            for (int i = 0; i < SIDE * SIDE; i++) {
                int blockX = chunkX * 16 + (i % SIDE) - 1;
                int blockZ = chunkZ * 16 + (i / SIDE) - 1;
                double carve = Layers.ravineProfile(blockX, blockZ);
                ground[i] = groundOf(blockX, blockZ, carve);
                int column = (blockX - chunkX * 16) + (blockZ - chunkZ * 16) * 16;
                if (column >= 0 && column < 256 && blockX >> 4 == chunkX && blockZ >> 4 == chunkZ) {
                    rock[column] = carve < ROCK_BELOW_PROFILE;
                }
            }
        }

        private int groundAt(int x, int z) {
            return ground[(x - chunkX * 16 + 1) + (z - chunkZ * 16 + 1) * SIDE];
        }

        /** Whether the water touches the block, over it or beside it. */
        private boolean exposed(int x, int y, int z) {
            return y >= groundAt(x, z) - 1 || y >= groundAt(x - 1, z) || y >= groundAt(x + 1, z) || y >= groundAt(x, z - 1) || y >= groundAt(x, z + 1);
        }
    }

    private SeaFloor() {
    }

    /**
     * The surface rules lay sand and gravel over whatever is the top of a column, the rock of a ravine included, so after them
     * every rock column of the chunk is made rock again from the bottom of its rock up to the floor.
     */
    public static void restoreRock(ChunkAccess chunk) {
        int minX = chunk.getPos().getMinBlockX();
        int minZ = chunk.getPos().getMinBlockZ();
        if (!Layers.nearRavine(minX + 8, minZ + 8, 12)) {
            return;
        }
        BlockPos.MutableBlockPos pos = new BlockPos.MutableBlockPos();
        for (int x = minX; x < minX + 16; x++) {
            for (int z = minZ; z < minZ + 16; z++) {
                if (ravineRock(x, RAVINE_FLOOR, z) == null) {
                    continue;
                }
                int ground = ROCK.get().groundAt(x, z);
                for (int y = RAVINE_FLOOR - SAND_DEPTH; y < ground; y++) {
                    chunk.setBlockState(pos.set(x, y, z), ravineRock(x, y, z), false);
                }
            }
        }
    }

    /**
     * The block of a ravine's wall, floor and the rock under them at this position, null where the floor is sand or under the
     * rock, which stops SAND_DEPTH under the ravine's floor. The rock is
     * stone, basalt, deepslate and tuff in strata that wave a little, with the odd glowing seam low down so a ravine shows from its rim.
     */
    public static BlockState ravineRock(int x, int y, int z) {
        RockChunk chunk = ROCK.get();
        if (chunk.chunkX != x >> 4 || chunk.chunkZ != z >> 4) {
            chunk.load(x, z);
        }
        if (y < RAVINE_FLOOR - SAND_DEPTH || !chunk.any || !chunk.rock[(x & 15) + (z & 15) * 16]) {
            return null;
        }
        long h = Layers.mix(((long) (x & 0xFFFFF) << 40) ^ ((long) (z & 0xFFFFF) << 20) ^ (y & 0xFFFFF));
        if (y >= RAVINE_FLOOR && chunk.exposed(x, y, z)) {
            BlockState lit = glow(x, y, z, h, chunk.groundAt(x, z));
            if (lit != null) {
                return lit;
            }
        }
        int layer = Math.floorDiv(y + (int) Math.round(fbm(DETAIL, x, z, 40, 2) * 9), 5);
        long layerHash = Layers.mix(layer * 0x2545f4914f6cdd1dL);
        int pick = (int) Math.floorMod(layerHash, (long) STRATA.length);
        if (Math.floorMod(h, 100L) < 14) {
            pick = (int) Math.floorMod(h >>> 20, (long) STRATA.length);
        }
        return STRATA[pick];
    }

    /** Lays glow lichen on some of the floor and the ledges of the ravines in the chunk, in the water that is the first block over the rock. */
    public static void growLichen(ChunkAccess chunk) {
        int minX = chunk.getPos().getMinBlockX();
        int minZ = chunk.getPos().getMinBlockZ();
        if (!Layers.nearRavine(minX + 8, minZ + 8, 12)) {
            return;
        }
        BlockPos.MutableBlockPos pos = new BlockPos.MutableBlockPos();
        for (int x = minX; x < minX + 16; x++) {
            for (int z = minZ; z < minZ + 16; z++) {
                if (ravineRock(x, RAVINE_FLOOR, z) == null) {
                    continue;
                }
                int ground = ROCK.get().groundAt(x, z);
                if (hashPerMille(x, z, ground) < Layers.RAVINE_LICHEN_PER_MILLE && chamberDistance(x, z) > Layers.VENT_FIELD_RADIUS
                        && chunk.getBlockState(pos.set(x, ground, z)).is(Blocks.WATER)) {
                    chunk.setBlockState(pos, LICHEN, false);
                }
            }
        }
    }

    /** The froglight or magma that lights the rock at this exposed block, or null where it is plain rock. */
    private static BlockState glow(int x, int y, int z, long hash, int ground) {
        double chamber = chamberDistance(x, z);
        boolean inChamber = chamber < Layers.VENT_RIM_RADIUS;
        if (y == ground - 1 && chamber > Layers.VENT_FIELD_RADIUS + 3 && chamber < Layers.VENT_FLAT_RADIUS + FLOOR_WARMTH_PAST_FLAT) {
            long roll = Math.floorMod(hash >>> 8, 1000L);
            if (roll < Layers.RAVINE_CHAMBER_MAGMA_PER_MILLE) {
                return MAGMA;
            }
            if (roll < Layers.RAVINE_CHAMBER_MAGMA_PER_MILLE + Layers.RAVINE_GLOW_PER_MILLE) {
                return OCHRE;
            }
        }
        double height = Mth.clamp((y - RAVINE_FLOOR) / (double) Layers.RAVINE_GLOW_HEIGHT, 0.0, 1.0);
        double perMille = Mth.lerp(height, Layers.RAVINE_GLOW_PER_MILLE, Layers.RAVINE_GLOW_TOP_PER_MILLE) * (inChamber ? Layers.RAVINE_CHAMBER_GLOW : 1);
        double band = perMille / 1000.0 * VEIN_BAND_PER_SHARE;
        if (Math.abs(VEIN.noise(x / VEIN_SCALE_XZ, y / VEIN_SCALE_Y, z / VEIN_SCALE_XZ)) >= band) {
            return null;
        }
        double kind = VEIN_KIND.noise(x / KIND_SCALE, y / KIND_SCALE, z / KIND_SCALE);
        if (inChamber) {
            return OCHRE;
        }
        return kind > PEARLESCENT_ABOVE ? PEARLESCENT : kind < VERDANT_BELOW ? VERDANT : OCHRE;
    }

    private static long hashPerMille(int x, int z, int y) {
        return Math.floorMod(Layers.mix(((long) (x & 0xFFFFF) << 40) ^ ((long) (z & 0xFFFFF) << 20) ^ (y & 0xFFFFF) ^ 0x1C4E7L), 1000L);
    }

    /** Blocks from a column to the centre of the vent chamber of the nearest site, infinite where there is none. */
    private static double chamberDistance(int x, int z) {
        long cellX = Math.round((x - (double) Layers.VENT_X) / Layers.VENT_GRID);
        long cellZ = Math.round((z - (double) Layers.VENT_Z) / Layers.VENT_GRID);
        return Layers.hasSite(cellX, cellZ) ? Math.hypot(x - Layers.siteX(cellX, cellZ), z - Layers.siteZ(cellX, cellZ)) : Double.POSITIVE_INFINITY;
    }

    private static ImprovedNoise noise(long seed) {
        return new ImprovedNoise(new XoroshiroRandomSource(seed));
    }

    private static double fbm(ImprovedNoise n, double x, double z, double scale, int octaves) {
        double sum = 0;
        double total = 0;
        double amplitude = 1;
        double frequency = 1.0 / scale;
        for (int i = 0; i < octaves; i++) {
            sum += amplitude * n.noise(x * frequency, 0.37 * (i + 1), z * frequency);
            total += amplitude;
            amplitude *= 0.5;
            frequency *= 2;
        }
        return sum / total;
    }

    private static double smooth(double edge0, double edge1, double v) {
        double t = Mth.clamp((v - edge0) / (edge1 - edge0), 0.0, 1.0);
        return t * t * (3 - 2 * t);
    }

    private static double distanceToGridPoint(double x, double z) {
        double dx = Math.abs(Mth.positiveModulo(x - GRID_OFFSET + GRID / 2, GRID) - GRID / 2);
        double dz = Math.abs(Mth.positiveModulo(z - GRID_OFFSET + GRID / 2, GRID) - GRID / 2);
        return Math.sqrt(dx * dx + dz * dz);
    }

    /** Blocks to the middle of the nearest dome basin, infinite where there is no dome. */
    private static double distanceToBasin(double blockX, double blockZ) {
        double centreX = DOME_X + DOME_GRID * Math.rint((blockX - DOME_X) / DOME_GRID);
        double centreZ = DOME_Z + DOME_GRID * Math.rint((blockZ - DOME_Z) / DOME_GRID);
        if (Math.hypot(centreX, centreZ) < DOME_FREE_RADIUS) {
            return Double.POSITIVE_INFINITY;
        }
        return Math.hypot(blockX - centreX, blockZ - centreZ);
    }

    /** The floor of a dome's basin at this distance from the dome's centre: the flat bottom, then the slope up to the plain. */
    private static double basinHeight(double distance) {
        return DOME_FLOOR + (BASE - DOME_FLOOR) * smooth(BASIN_FLOOR_RADIUS, BASIN_RIM_RADIUS, distance);
    }

    /** The y of the first water block above the sea floor at this column (the floor's top block is one below). */
    public static int height(int blockX, int blockZ) {
        return groundOf(blockX, blockZ, Layers.ravineProfile(blockX, blockZ));
    }

    private static int groundOf(int blockX, int blockZ, double carve) {
        int plain = plainHeight(blockX, blockZ);
        return carve >= 1.0 ? plain : (int) Math.floor(RAVINE_FLOOR + (plain - RAVINE_FLOOR) * carve + 0.5);
    }

    private static int plainHeight(int blockX, int blockZ) {
        double basinDistance = distanceToBasin(blockX, blockZ);
        double flat = smooth(DOME_FLAT, DOME_BLEND, distanceToGridPoint(blockX, blockZ))
                * smooth(SPAWN_FLAT, SPAWN_BLEND, Math.sqrt((double) blockX * blockX + (double) blockZ * blockZ))
                * smooth(BASIN_RIM_RADIUS, BASIN_RELIEF_RADIUS, basinDistance);
        if (flat <= 0.0) {
            return (int) Math.round(Double.isInfinite(basinDistance) ? BASE : basinHeight(basinDistance));
        }
        double x = blockX + 140 * fbm(WARP_X, blockX, blockZ, 600, 2);
        double z = blockZ + 140 * fbm(WARP_Z, blockX, blockZ, 600, 2);

        double relief = fbm(PLATE, x, z, 1500, 3) * 20;

        double ridge = Mth.clamp(1 - Math.abs(fbm(RIDGE, x, z, 700, 3)) * 5, 0, 1);
        relief += ridge * ridge * 48 * smooth(-0.1, 0.3, fbm(RIDGE_MASK, x, z, 2200, 2));

        double trench = Mth.clamp(1 - Math.abs(fbm(TRENCH, x, z, 900, 2)) * 9, 0, 1);
        relief -= trench * trench * 40;

        double mount = fbm(MOUNT, x, z, 280, 2);
        relief += Math.max(0, mount - 0.3) / 0.7 * 60;

        relief += fbm(HILL, x, z, 130, 3) * 10;
        relief += fbm(DETAIL, x, z, 32, 2) * 3;

        return Mth.clamp((int) Math.round(BASE + relief * flat), MIN, MAX);
    }
}
