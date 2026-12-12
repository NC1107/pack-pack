package dev.nc1107.packpack;

import com.mojang.serialization.Codec;
import com.mojang.serialization.codecs.RecordCodecBuilder;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.core.HolderSet;
import net.minecraft.core.registries.Registries;
import net.minecraft.core.RegistryCodecs;
import net.minecraft.tags.BlockTags;
import net.minecraft.tags.FluidTags;
import net.minecraft.server.level.WorldGenRegion;
import net.minecraft.util.RandomSource;
import net.minecraft.world.level.ChunkPos;
import net.minecraft.world.level.StructureManager;
import net.minecraft.world.level.WorldGenLevel;
import net.minecraft.world.level.block.Blocks;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.levelgen.Heightmap;
import net.minecraft.world.level.levelgen.feature.Feature;
import net.minecraft.world.level.levelgen.feature.FeaturePlaceContext;
import net.minecraft.world.level.levelgen.feature.configurations.FeatureConfiguration;
import net.minecraft.world.level.levelgen.structure.Structure;
import net.minecraft.world.level.levelgen.structure.StructureStart;
import net.neoforged.bus.api.IEventBus;
import net.neoforged.neoforge.registries.DeferredHolder;
import net.neoforged.neoforge.registries.DeferredRegister;

/**
 * Small patches of rich sea sediment on the sea floor. Two features share the same patch:
 * <ul>
 * <li>{@code packpack_tweaks:sediment_patch} puts one patch on the floor under its origin's column, which is what the
 * salvage wrecks near spawn (built by functions, not structures) place around themselves with {@code /place feature};</li>
 * <li>{@code packpack_tweaks:structure_sediment} puts patches around every structure of a tag that reaches the
 * chunk it runs in, so the wrecks and ruins of the open sea are worth a look;</li>
 * <li>{@code packpack_tweaks:open_sea_sediment} puts one patch at its origin like the first, but never near the start
 * or a dome, so a rare patch also turns up on the bare floor between them.</li>
 * </ul>
 * A patch only replaces sand and gravel under open water, so it never touches a hull, a ruin's own floor or a dome's
 * dry ground.
 */
public final class SedimentPatches {
    private static final DeferredRegister<Feature<?>> FEATURES = DeferredRegister.create(Registries.FEATURE, PackPackTweaks.MOD_ID);

    public static final DeferredHolder<Feature<?>, Feature<PatchConfig>> PATCH = FEATURES.register("sediment_patch", PatchFeature::new);
    public static final DeferredHolder<Feature<?>, Feature<AroundStructuresConfig>> AROUND_STRUCTURES =
            FEATURES.register("structure_sediment", AroundStructuresFeature::new);
    public static final DeferredHolder<Feature<?>, Feature<PatchConfig>> OPEN_SEA = FEATURES.register("open_sea_sediment", OpenSeaFeature::new);

    private static final int FLOOR_UP = 4;
    private static final int FLOOR_DOWN = 6;

    private SedimentPatches() {
    }

    public static void register(IEventBus modBus) {
        FEATURES.register(modBus);
    }

    public record PatchConfig(int radius) implements FeatureConfiguration {
        public static final Codec<PatchConfig> CODEC = RecordCodecBuilder.create(i -> i.group(
                Codec.intRange(1, 4).fieldOf("radius").forGetter(PatchConfig::radius)).apply(i, PatchConfig::new));
    }

    public record AroundStructuresConfig(HolderSet<Structure> structures, int minPatches, int maxPatches, int radius)
            implements FeatureConfiguration {
        public static final Codec<AroundStructuresConfig> CODEC = RecordCodecBuilder.create(i -> i.group(
                RegistryCodecs.homogeneousList(Registries.STRUCTURE).fieldOf("structures").forGetter(AroundStructuresConfig::structures),
                Codec.intRange(0, 8).fieldOf("min_patches").forGetter(AroundStructuresConfig::minPatches),
                Codec.intRange(0, 8).fieldOf("max_patches").forGetter(AroundStructuresConfig::maxPatches),
                Codec.intRange(1, 4).fieldOf("radius").forGetter(AroundStructuresConfig::radius)).apply(i, AroundStructuresConfig::new));
    }

    private static final class PatchFeature extends Feature<PatchConfig> {
        PatchFeature() {
            super(PatchConfig.CODEC);
        }

        /**
         * The wrecks' functions run long after generation, where the ocean floor heightmap read the sea's surface in a
         * live run, so the floor is found from the top of the column down as the wreck placer finds it.
         */
        @Override
        public boolean place(FeaturePlaceContext<PatchConfig> context) {
            WorldGenLevel level = context.level();
            BlockPos at = context.origin();
            int floor = sturdyTop(level, at.getX(), at.getZ());
            return placePatch(level, at.getX(), floor, at.getZ(), context.config().radius(), context.random()) > 0;
        }

        private static int sturdyTop(WorldGenLevel level, int x, int z) {
            BlockPos.MutableBlockPos pos = new BlockPos.MutableBlockPos();
            for (int y = level.getHeight(Heightmap.Types.WORLD_SURFACE, x, z); y >= level.getMinBuildHeight(); y--) {
                pos.set(x, y, z);
                if (level.getBlockState(pos).isFaceSturdy(level, pos, Direction.UP)) {
                    return y;
                }
            }
            return level.getMinBuildHeight();
        }
    }

    private static final class OpenSeaFeature extends Feature<PatchConfig> {
        OpenSeaFeature() {
            super(PatchConfig.CODEC);
        }

        @Override
        public boolean place(FeaturePlaceContext<PatchConfig> context) {
            BlockPos at = context.origin();
            ChunkPos chunk = new ChunkPos(at);
            if (PatchLayout.nearStart(chunk) || DomeClearance.reaches(chunk) || VentLayout.crowds(chunk.getMiddleBlockX(), chunk.getMiddleBlockZ())) {
                return false;
            }
            return placePatch(context.level(), at.getX(), at.getY(), at.getZ(), context.config().radius(), context.random()) > 0;
        }
    }

    private static final class AroundStructuresFeature extends Feature<AroundStructuresConfig> {
        AroundStructuresFeature() {
            super(AroundStructuresConfig.CODEC);
        }

        @Override
        public boolean place(FeaturePlaceContext<AroundStructuresConfig> context) {
            WorldGenLevel level = context.level();
            ChunkPos chunk = new ChunkPos(context.origin());
            AroundStructuresConfig config = context.config();
            if (PatchLayout.nearStart(chunk) || DomeClearance.reaches(chunk) || VentLayout.crowds(chunk.getMiddleBlockX(), chunk.getMiddleBlockZ())) {
                return false;
            }
            var registry = level.registryAccess().registryOrThrow(Registries.STRUCTURE);
            boolean placed = false;
            for (StructureStart start : structures(level).startsForStructure(chunk, s -> config.structures().contains(registry.wrapAsHolder(s)))) {
                if (!start.isValid()) {
                    continue;
                }
                for (PatchLayout.Spot spot : PatchLayout.spots(start.getBoundingBox(), config.minPatches(), config.maxPatches())) {
                    if (new ChunkPos(new BlockPos(spot.x(), 0, spot.z())).equals(chunk)) {
                        int hintY = level.getHeight(Heightmap.Types.OCEAN_FLOOR_WG, spot.x(), spot.z());
                        placed |= placePatch(level, spot.x(), hintY, spot.z(), config.radius(), RandomSource.create(spot.seed())) > 0;
                    }
                }
            }
            return placed;
        }
    }

    private static StructureManager structures(WorldGenLevel level) {
        StructureManager manager = level.getLevel().structureManager();
        return level instanceof WorldGenRegion region ? manager.forWorldGenRegion(region) : manager;
    }

    /** Places a patch and returns how many blocks it replaced. */
    static int placePatch(WorldGenLevel level, int x, int hintY, int z, int radius, RandomSource random) {
        BlockState rich = SeaSediment.RICH_BLOCK.get().defaultBlockState();
        int centreFloor = floorUnder(level, x, z, hintY);
        if (centreFloor == Integer.MIN_VALUE) {
            return 0;
        }
        int placed = 0;
        for (int[] cell : PatchLayout.shape(radius, random)) {
            int cx = x + cell[0];
            int cz = z + cell[1];
            int depth = PatchLayout.depthAt(cell[0], cell[1], random);
            int floor = floorUnder(level, cx, cz, centreFloor + 1);
            for (int i = 0; floor != Integer.MIN_VALUE && i < depth; i++) {
                BlockPos pos = new BlockPos(cx, floor - i, cz);
                if (!isLooseGround(level.getBlockState(pos))) {
                    break;
                }
                level.setBlock(pos, rich, 2);
                placed++;
            }
        }
        return placed;
    }

    /** The y of the topmost sand or gravel block with open water over it near the hint, or MIN_VALUE without one. */
    private static int floorUnder(WorldGenLevel level, int x, int z, int hintY) {
        if (!level.hasChunk(x >> 4, z >> 4)) {
            return Integer.MIN_VALUE;
        }
        for (int y = hintY + FLOOR_UP; y >= hintY - FLOOR_DOWN; y--) {
            BlockPos pos = new BlockPos(x, y, z);
            if (level.getFluidState(pos.above()).is(FluidTags.WATER) && isLooseGround(level.getBlockState(pos))) {
                return y;
            }
        }
        return Integer.MIN_VALUE;
    }

    private static boolean isLooseGround(BlockState state) {
        return state.is(BlockTags.SAND) || state.is(Blocks.GRAVEL);
    }
}
