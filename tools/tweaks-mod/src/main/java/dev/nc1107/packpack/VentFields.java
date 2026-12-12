package dev.nc1107.packpack;

import java.util.List;
import net.minecraft.ChatFormatting;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.core.particles.ParticleTypes;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.core.registries.Registries;
import net.minecraft.nbt.CompoundTag;
import net.minecraft.network.chat.Component;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.tags.BlockTags;
import net.minecraft.tags.FluidTags;
import net.minecraft.util.RandomSource;
import net.minecraft.core.HolderLookup;
import net.minecraft.world.item.BlockItem;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.TooltipFlag;
import net.minecraft.world.level.ChunkPos;
import net.minecraft.world.level.Level;
import net.minecraft.world.level.WorldGenLevel;
import net.minecraft.world.level.block.BaseEntityBlock;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.Blocks;
import net.minecraft.world.level.block.RenderShape;
import net.minecraft.world.level.block.SoundType;
import net.minecraft.world.level.block.entity.BlockEntity;
import net.minecraft.world.level.block.entity.BlockEntityTicker;
import net.minecraft.world.level.block.entity.BlockEntityType;
import net.minecraft.world.level.block.state.BlockBehaviour;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.levelgen.feature.Feature;
import net.minecraft.world.level.levelgen.feature.FeaturePlaceContext;
import net.minecraft.world.level.levelgen.feature.configurations.NoneFeatureConfiguration;
import net.minecraft.world.level.material.MapColor;
import net.neoforged.bus.api.IEventBus;
import org.jetbrains.annotations.Nullable;
import net.neoforged.neoforge.registries.DeferredBlock;
import net.neoforged.neoforge.registries.DeferredHolder;
import net.neoforged.neoforge.registries.DeferredItem;
import net.neoforged.neoforge.registries.DeferredRegister;

import com.mojang.serialization.MapCodec;

/**
 * The hydrothermal vent fields in the hollows between the domes ({@link VentLayout}): a ring of dark rock chimneys round
 * a tall one that carries the vent core, and GregTech's own ore (the basalt variants) in clusters on the floor
 * around them, the only ore in the world. The core is what makes a field worth a second visit: it puts ore back into the
 * spots that were mined out, slowly, a few days of the game to a whole field.
 */
public final class VentFields {
    private static final DeferredRegister.Blocks BLOCKS = DeferredRegister.createBlocks(PackPackTweaks.MOD_ID);
    private static final DeferredRegister<BlockEntityType<?>> BLOCK_ENTITIES =
            DeferredRegister.create(Registries.BLOCK_ENTITY_TYPE, PackPackTweaks.MOD_ID);
    private static final DeferredRegister<Feature<?>> FEATURES = DeferredRegister.create(Registries.FEATURE, PackPackTweaks.MOD_ID);

    /** Game ticks one ore takes to grow back, and how many a core makes up for after being away: a field is whole after a couple of weeks. */
    public static final int GROW_TICKS = 6000;
    public static final int MAX_CATCH_UP = 16;
    private static final int CHECK_TICKS = 100;
    private static final int STEAM_TICKS = 10;
    private static final float BLAST_RESISTANCE = 3_600_000.0f;
    /** How far from the middle the floor is scorched dark, solidly and in patches. */
    private static final int SCORCH_SOLID = 13;
    private static final int SCORCH_PATCHY = 22;

    public static final DeferredBlock<VentCore> CORE = BLOCKS.register("vent_core", () -> new VentCore(
            BlockBehaviour.Properties.of()
                    .mapColor(MapColor.COLOR_ORANGE)
                    .strength(-1.0f, BLAST_RESISTANCE)
                    .lightLevel(state -> 12)
                    .sound(SoundType.NETHERITE_BLOCK)
                    .noLootTable()));

    public static final DeferredItem<BlockItem> CORE_ITEM = PackPackItems.ITEMS.register("vent_core", () -> new BlockItem(CORE.get(), new Item.Properties()) {
        @Override
        public void appendHoverText(ItemStack stack, TooltipContext context, List<Component> lines, TooltipFlag flag) {
            lines.add(Component.translatable("block.packpack_tweaks.vent_core.tooltip").withStyle(ChatFormatting.GRAY));
        }
    });

    public static final DeferredHolder<BlockEntityType<?>, BlockEntityType<VentCoreEntity>> CORE_ENTITY =
            BLOCK_ENTITIES.register("vent_core", () -> BlockEntityType.Builder.of(VentCoreEntity::new, CORE.get()).build(null));

    public static final DeferredHolder<Feature<?>, Feature<NoneFeatureConfiguration>> FIELD = FEATURES.register("vent_field", FieldFeature::new);

    private VentFields() {
    }

    public static void register(IEventBus modBus) {
        BLOCKS.register(modBus);
        BLOCK_ENTITIES.register(modBus);
        FEATURES.register(modBus);
    }

    /** The y of the floor's top block under a field. */
    public static int floorTop() {
        return VentLayout.FLOOR_Y - 1;
    }

    /** The core is only one when a field's site is at its column, so a placed one grows nothing. */
    public static boolean isCoreSite(BlockPos pos) {
        return pos.getY() == VentLayout.coreY() && VentLayout.isSite(pos.getX(), pos.getZ());
    }

    @Nullable
    static Block oreBlock(VentLayout.Ore ore) {
        ResourceLocation id = ResourceLocation.parse(ore.block());
        return BuiltInRegistries.BLOCK.containsKey(id) ? BuiltInRegistries.BLOCK.get(id) : null;
    }

    public static final class VentCore extends BaseEntityBlock {
        public static final MapCodec<VentCore> CODEC = simpleCodec(VentCore::new);

        public VentCore(Properties properties) {
            super(properties);
        }

        @Override
        protected MapCodec<? extends BaseEntityBlock> codec() {
            return CODEC;
        }

        @Override
        protected RenderShape getRenderShape(BlockState state) {
            return RenderShape.MODEL;
        }

        @Override
        public BlockEntity newBlockEntity(BlockPos pos, BlockState state) {
            return new VentCoreEntity(pos, state);
        }

        @Override
        public <T extends BlockEntity> BlockEntityTicker<T> getTicker(Level level, BlockState state, BlockEntityType<T> type) {
            return level.isClientSide || type != CORE_ENTITY.get() ? null
                    : (world, pos, blockState, entity) -> ((VentCoreEntity) entity).tick((ServerLevel) world);
        }
    }

    /** Keeps when it last grew, and puts ore back into the field's empty spots as the game's days pass. */
    public static final class VentCoreEntity extends BlockEntity {
        private static final long UNSET = Long.MIN_VALUE;
        private long lastCheck = UNSET;

        public VentCoreEntity(BlockPos pos, BlockState state) {
            super(CORE_ENTITY.get(), pos, state);
        }

        @Override
        protected void saveAdditional(CompoundTag tag, HolderLookup.Provider registries) {
            super.saveAdditional(tag, registries);
            tag.putLong("last_check", lastCheck);
        }

        @Override
        protected void loadAdditional(CompoundTag tag, HolderLookup.Provider registries) {
            super.loadAdditional(tag, registries);
            lastCheck = tag.contains("last_check") ? tag.getLong("last_check") : UNSET;
        }

        void tick(ServerLevel level) {
            long now = level.getGameTime();
            if (now % STEAM_TICKS == 0) {
                level.sendParticles(ParticleTypes.BUBBLE_COLUMN_UP, worldPosition.getX() + 0.5, worldPosition.getY() + 1.2,
                        worldPosition.getZ() + 0.5, 3, 0.25, 0.4, 0.25, 0.05);
            }
            if (now % CHECK_TICKS == 0 && isCoreSite(worldPosition)) {
                grow(level, now);
            }
        }

        /** Ore that grew back since the last check, at most {@link #MAX_CATCH_UP}; the clock keeps still while the field is whole. */
        void grow(ServerLevel level, long now) {
            if (lastCheck == UNSET) {
                lastCheck = now;
                setChanged();
                return;
            }
            int due = (int) Math.min(MAX_CATCH_UP, (now - lastCheck) / GROW_TICKS);
            if (due == 0) {
                lastCheck = hasEmptySpot(level) ? lastCheck : now;
                return;
            }
            int grown = 0;
            for (int i = 0; i < due; i++) {
                grown += growOne(level) ? 1 : 0;
            }
            lastCheck = grown < due || due == MAX_CATCH_UP ? now : lastCheck + (long) due * GROW_TICKS;
            setChanged();
        }

        /** Rewinds the clock, so a test or an operator need not wait days for a field to grow. */
        public void age(long ticks) {
            lastCheck = (lastCheck == UNSET ? level.getGameTime() : lastCheck) - ticks;
            setChanged();
        }

        private boolean hasEmptySpot(ServerLevel level) {
            return VentLayout.plan(site()).ores().stream().anyMatch(spot -> isEmpty(level, spotPos(spot)) && oreBlock(spot.ore()) != null);
        }

        private VentLayout.Site site() {
            return new VentLayout.Site(worldPosition.getX(), worldPosition.getZ());
        }

        private BlockPos spotPos(VentLayout.OreSpot spot) {
            return new BlockPos(worldPosition.getX() + spot.dx(), floorTop(), worldPosition.getZ() + spot.dz());
        }

        static boolean isEmpty(ServerLevel level, BlockPos pos) {
            return level.getBlockState(pos).is(Blocks.WATER) && level.getBlockState(pos.below()).isFaceSturdy(level, pos.below(), Direction.UP)
                    && level.getFluidState(pos.above()).is(FluidTags.WATER);
        }

        private boolean growOne(ServerLevel level) {
            List<VentLayout.OreSpot> spots = new java.util.ArrayList<>(VentLayout.plan(site()).ores());
            java.util.Collections.shuffle(spots, new java.util.Random(level.random.nextLong()));
            for (VentLayout.OreSpot spot : spots) {
                BlockPos pos = spotPos(spot);
                Block ore = oreBlock(spot.ore());
                if (ore != null && level.hasChunkAt(pos) && isEmpty(level, pos)) {
                    level.setBlockAndUpdate(pos, ore.defaultBlockState());
                    level.sendParticles(ParticleTypes.BUBBLE_POP, pos.getX() + 0.5, pos.getY() + 1.1, pos.getZ() + 0.5, 6, 0.3, 0.2, 0.3, 0.02);
                    return true;
                }
            }
            return false;
        }
    }

    private static final class FieldFeature extends Feature<NoneFeatureConfiguration> {
        FieldFeature() {
            super(NoneFeatureConfiguration.CODEC);
        }

        @Override
        public boolean place(FeaturePlaceContext<NoneFeatureConfiguration> context) {
            WorldGenLevel level = context.level();
            ChunkPos chunk = new ChunkPos(context.origin());
            boolean placed = false;
            for (VentLayout.Site site : VentLayout.near(chunk.getMiddleBlockX(), chunk.getMiddleBlockZ(), VentLayout.FIELD_RADIUS + 12)) {
                placed |= placeIn(level, chunk, site, VentLayout.plan(site));
            }
            return placed;
        }

        private static boolean placeIn(WorldGenLevel level, ChunkPos chunk, VentLayout.Site site, VentLayout.Plan plan) {
            boolean placed = false;
            for (int x = chunk.getMinBlockX(); x <= chunk.getMaxBlockX(); x++) {
                for (int z = chunk.getMinBlockZ(); z <= chunk.getMaxBlockZ(); z++) {
                    int dx = x - site.x();
                    int dz = z - site.z();
                    double away = Math.hypot(dx, dz);
                    if (away <= VentLayout.FIELD_RADIUS + 2) {
                        placed |= placeColumn(level, site, plan, x, z, dx, dz, away);
                    }
                }
            }
            return placed;
        }

        private static boolean placeColumn(WorldGenLevel level, VentLayout.Site site, VentLayout.Plan plan, int x, int z, int dx, int dz, double away) {
            int floor = floorY(level, x, z);
            if (floor == Integer.MIN_VALUE) {
                return false;
            }
            BlockPos.MutableBlockPos pos = new BlockPos.MutableBlockPos(x, floor, z);
            RandomSource random = RandomSource.create(VentLayout.mix(((long) x << 32) ^ (z & 0xffffffffL)));
            if (isLooseGround(level.getBlockState(pos)) && away <= SCORCH_PATCHY && (away <= SCORCH_SOLID || random.nextInt(3) == 0)) {
                level.setBlock(pos, (random.nextBoolean() ? Blocks.BLACKSTONE : Blocks.BASALT).defaultBlockState(), 2);
            }
            for (VentLayout.OreSpot spot : plan.ores()) {
                if (spot.dx() == dx && spot.dz() == dz) {
                    Block ore = oreBlock(spot.ore());
                    if (ore != null && canReplace(level.getBlockState(pos))) {
                        level.setBlock(pos, ore.defaultBlockState(), 2);
                    }
                }
            }
            return raiseChimneys(level, plan, pos, floor, dx, dz, random);
        }

        private static boolean raiseChimneys(WorldGenLevel level, VentLayout.Plan plan, BlockPos.MutableBlockPos pos, int floor, int dx, int dz,
                                             RandomSource random) {
            int height = 0;
            boolean top = false;
            for (VentLayout.Chimney chimney : plan.chimneys()) {
                for (int k = chimney.height() - 1; k >= height; k--) {
                    int ring = (int) Math.round(chimney.radius() * (1 - k / (double) chimney.height()));
                    int ox = dx - chimney.dx();
                    int oz = dz - chimney.dz();
                    if (ox * ox + oz * oz <= ring * ring + (ring > 0 ? 1 : 0)) {
                        height = k + 1;
                        top = k == chimney.height() - 1;
                        break;
                    }
                }
            }
            if (height == 0) {
                return false;
            }
            boolean central = dx == 0 && dz == 0;
            for (int k = 0; k < height; k++) {
                pos.setY(floor + 1 + k);
                if (!isOpen(level.getBlockState(pos))) {
                    return k > 0;
                }
                BlockState block;
                if (k == height - 1 && top && central) {
                    block = CORE.get().defaultBlockState();
                } else if (k == height - 1 && top) {
                    block = Blocks.MAGMA_BLOCK.defaultBlockState();
                } else {
                    int roll = random.nextInt(20);
                    block = (roll < 8 ? Blocks.SMOOTH_BASALT : roll < 15 ? Blocks.BASALT : Blocks.BLACKSTONE).defaultBlockState();
                }
                level.setBlock(pos, block, 2);
            }
            return true;
        }

        /** The y of the floor's top block in a column: the highest ground, whatever grows or lies on it (a reef over the hollow's edge). */
        private static int floorY(WorldGenLevel level, int x, int z) {
            BlockPos.MutableBlockPos pos = new BlockPos.MutableBlockPos();
            for (int y = VentLayout.FLOOR_Y + 14; y >= VentLayout.FLOOR_Y - 8; y--) {
                pos.set(x, y, z);
                BlockState state = level.getBlockState(pos);
                if (canReplace(state)) {
                    return y;
                }
            }
            return Integer.MIN_VALUE;
        }

        private static boolean isOpen(BlockState state) {
            return state.is(Blocks.WATER) || state.isAir() || state.canBeReplaced() || state.is(Blocks.KELP) || state.is(Blocks.KELP_PLANT);
        }

        private static boolean canReplace(BlockState state) {
            return isLooseGround(state) || state.is(Blocks.BLACKSTONE) || state.is(Blocks.BASALT) || state.is(SeaSediment.RICH_BLOCK.get());
        }

        private static boolean isLooseGround(BlockState state) {
            return state.is(BlockTags.SAND) || state.is(Blocks.GRAVEL) || state.is(Blocks.CLAY);
        }
    }
}
