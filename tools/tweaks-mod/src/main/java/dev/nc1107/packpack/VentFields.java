package dev.nc1107.packpack;

import java.util.List;
import net.minecraft.ChatFormatting;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.core.particles.DustParticleOptions;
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
import org.joml.Vector3f;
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
    private static final int PLUME_TICKS = 2;
    private static final int PLUME_RANGE = 48;
    private static final float BLAST_RESISTANCE = 3_600_000.0f;
    /** Plants are cleared from the floor this far from a field's middle, thinning out over the last {@link #PLANT_FADE} blocks. */
    private static final int PLACE_RADIUS = VentLayout.FLAT_RADIUS + 12;
    private static final int PLANT_FADE = 12;
    /** A seagrass patch placed by the next chunk reaches this far into this one after it was cleared, so the clearing reaches as far into the neighbours. */
    private static final int PLANT_SPILL = 8;
    private static final int PLANT_HEIGHT = 34;
    /** Unsupported plants are swept from the columns of the chunks this far from a field's middle, which takes in the whole hollow's rim. */
    private static final int SWEEP_RADIUS = VentLayout.RIM_RADIUS + 16;
    /** Kelp grows up to 75 blocks tall from a floor that lies anywhere on the plain, so a column is swept from the lowest floor to the sea's surface. */
    private static final int SWEEP_FROM = WorldLayers.SEA_FLOOR_MIN_Y;
    private static final int SWEEP_TO = 62;
    private static final DustParticleOptions SOOT = new DustParticleOptions(new Vector3f(0.16f, 0.14f, 0.13f), 3.5f);

    public static final DeferredBlock<VentCore> CORE = BLOCKS.register("vent_core", () -> new VentCore(
            BlockBehaviour.Properties.of()
                    .mapColor(MapColor.COLOR_ORANGE)
                    .strength(-1.0f, BLAST_RESISTANCE)
                    .lightLevel(state -> 12)
                    .sound(SoundType.NETHERITE_BLOCK)
                    .noLootTable()));

    public static final DeferredBlock<VentNozzle> NOZZLE = BLOCKS.register("vent_nozzle", () -> new VentNozzle(
            BlockBehaviour.Properties.of()
                    .mapColor(MapColor.COLOR_BLACK)
                    .strength(4.0f, 12.0f)
                    .lightLevel(state -> 12)
                    .sound(SoundType.BASALT)
                    .noLootTable()));

    public static final DeferredItem<BlockItem> CORE_ITEM = PackPackItems.ITEMS.register("vent_core", () -> new BlockItem(CORE.get(), new Item.Properties()) {
        @Override
        public void appendHoverText(ItemStack stack, TooltipContext context, List<Component> lines, TooltipFlag flag) {
            lines.add(Component.translatable("block.packpack_tweaks.vent_core.tooltip", GROW_TICKS / 1200).withStyle(ChatFormatting.GRAY));
        }
    });

    public static final DeferredItem<BlockItem> NOZZLE_ITEM =
            PackPackItems.ITEMS.register("vent_nozzle", () -> new BlockItem(NOZZLE.get(), new Item.Properties()));

    public static final DeferredHolder<BlockEntityType<?>, BlockEntityType<VentCoreEntity>> CORE_ENTITY =
            BLOCK_ENTITIES.register("vent_core", () -> BlockEntityType.Builder.of(VentCoreEntity::new, CORE.get()).build(null));

    public static final DeferredHolder<BlockEntityType<?>, BlockEntityType<VentNozzleEntity>> NOZZLE_ENTITY =
            BLOCK_ENTITIES.register("vent_nozzle", () -> BlockEntityType.Builder.of(VentNozzleEntity::new, NOZZLE.get()).build(null));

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
            if (type != CORE_ENTITY.get()) {
                return null;
            }
            return level.isClientSide ? (world, pos, blockState, entity) -> plume(world, pos)
                    : (world, pos, blockState, entity) -> ((VentCoreEntity) entity).tick((ServerLevel) world);
        }
    }

    /** A black smoker's nozzle: the glowing top of a chimney that sends up a column of soot and bubbles. */
    public static final class VentNozzle extends BaseEntityBlock {
        public static final MapCodec<VentNozzle> CODEC = simpleCodec(VentNozzle::new);

        public VentNozzle(Properties properties) {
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
            return new VentNozzleEntity(pos, state);
        }

        @Override
        public <T extends BlockEntity> BlockEntityTicker<T> getTicker(Level level, BlockState state, BlockEntityType<T> type) {
            return level.isClientSide && type == NOZZLE_ENTITY.get() ? (world, pos, blockState, entity) -> plume(world, pos) : null;
        }
    }

    public static final class VentNozzleEntity extends BlockEntity {
        public VentNozzleEntity(BlockPos pos, BlockState state) {
            super(NOZZLE_ENTITY.get(), pos, state);
        }
    }

    /** Client-side only and only when a player is near, so a field far away costs nothing. */
    static void plume(Level level, BlockPos pos) {
        if (level.getGameTime() % PLUME_TICKS != 0 || level.getNearestPlayer(pos.getX(), pos.getY(), pos.getZ(), PLUME_RANGE, false) == null) {
            return;
        }
        RandomSource random = level.random;
        double x = pos.getX() + 0.5 + (random.nextDouble() - 0.5) * 0.4;
        double z = pos.getZ() + 0.5 + (random.nextDouble() - 0.5) * 0.4;
        level.addParticle(SOOT, x, pos.getY() + 1.1, z, (random.nextDouble() - 0.5) * 0.02, 0.18, (random.nextDouble() - 0.5) * 0.02);
        level.addParticle(ParticleTypes.SQUID_INK, x, pos.getY() + 1.2, z, 0, 0.07, 0);
        level.addParticle(ParticleTypes.BUBBLE_COLUMN_UP, x, pos.getY() + 1.0, z, 0, 0.1, 0);
        if (random.nextInt(3) == 0) {
            level.addParticle(ParticleTypes.BUBBLE_COLUMN_UP, x, pos.getY() + 1.4, z, 0, 0.1, 0);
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
            return new BlockPos(worldPosition.getX() + spot.dx(), floorTop() + spot.dy(), worldPosition.getZ() + spot.dz());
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
            for (VentLayout.Site site : VentLayout.near(chunk.getMiddleBlockX(), chunk.getMiddleBlockZ(), PLACE_RADIUS + 12)) {
                placed |= placeIn(level, chunk, site, VentLayout.plan(site));
                clearSpilledPlants(level, chunk, site);
                restoreSpilledOre(level, chunk, VentLayout.plan(site), site);
            }
            sweepUnsupported(level, chunk, context.origin());
            return placed;
        }

        /**
         * Clearing the floor of a field takes the base of a stalk of kelp and leaves the rest of it hanging in the water, and so
         * does a seagrass patch of a later chunk over a cleared column. Every plant that stands on nothing goes, from the
         * floor up, so what hangs over a base that went goes with it whatever order the chunks were made in.
         */
        private static void sweepUnsupported(WorldGenLevel level, ChunkPos chunk, BlockPos origin) {
            List<VentLayout.Site> sites = VentLayout.near(origin.getX(), origin.getZ(), SWEEP_RADIUS + 24);
            if (sites.isEmpty()) {
                return;
            }
            BlockPos.MutableBlockPos pos = new BlockPos.MutableBlockPos();
            for (int x = chunk.getMinBlockX() - PLANT_SPILL; x <= chunk.getMaxBlockX() + PLANT_SPILL; x++) {
                for (int z = chunk.getMinBlockZ() - PLANT_SPILL; z <= chunk.getMaxBlockZ() + PLANT_SPILL; z++) {
                    if (withinSweep(sites, x, z)) {
                        sweepColumn(level, pos, x, z);
                    }
                }
            }
        }

        private static boolean withinSweep(List<VentLayout.Site> sites, int x, int z) {
            for (VentLayout.Site site : sites) {
                if (Math.hypot(x - site.x(), z - site.z()) <= SWEEP_RADIUS) {
                    return true;
                }
            }
            return false;
        }

        private static void sweepColumn(WorldGenLevel level, BlockPos.MutableBlockPos pos, int x, int z) {
            for (int y = SWEEP_FROM; y <= SWEEP_TO; y++) {
                pos.set(x, y, z);
                BlockState state = level.getBlockState(pos);
                if (needsGround(state) && !isHeld(level, pos, state)) {
                    level.setBlock(pos, Blocks.WATER.defaultBlockState(), 2);
                }
            }
        }

        private static boolean needsGround(BlockState state) {
            return isWaterPlant(state) || state.is(Blocks.SEA_PICKLE) || state.is(BlockTags.CORALS);
        }

        private static boolean isHeld(WorldGenLevel level, BlockPos pos, BlockState state) {
            BlockPos below = pos.below();
            BlockState under = level.getBlockState(below);
            boolean stalk = state.is(Blocks.KELP) || state.is(Blocks.KELP_PLANT);
            boolean standsOnItsOwn = stalk ? under.is(Blocks.KELP) || under.is(Blocks.KELP_PLANT) : state.is(Blocks.TALL_SEAGRASS) && under.is(Blocks.TALL_SEAGRASS);
            return standsOnItsOwn || under.isFaceSturdy(level, below, Direction.UP);
        }

        /** The vegetation of this chunk has just been placed, and it can lie over a neighbour's columns that were cleared before it. */
        private static void clearSpilledPlants(WorldGenLevel level, ChunkPos chunk, VentLayout.Site site) {
            BlockPos.MutableBlockPos pos = new BlockPos.MutableBlockPos();
            for (int x = chunk.getMinBlockX() - PLANT_SPILL; x <= chunk.getMaxBlockX() + PLANT_SPILL; x++) {
                for (int z = chunk.getMinBlockZ() - PLANT_SPILL; z <= chunk.getMaxBlockZ() + PLANT_SPILL; z++) {
                    double away = Math.hypot(x - site.x(), z - site.z());
                    boolean inChunk = x >> 4 == chunk.x && z >> 4 == chunk.z;
                    if (inChunk || away > PLACE_RADIUS || keepsPlants(away, columnRandom(x, z))) {
                        continue;
                    }
                    for (int y = VentLayout.FLOOR_Y - 2; y <= VentLayout.FLOOR_Y + PLANT_HEIGHT; y++) {
                        pos.set(x, y, z);
                        if (isWaterPlant(level.getBlockState(pos))) {
                            level.setBlock(pos, Blocks.WATER.defaultBlockState(), 2);
                        }
                    }
                }
            }
        }

        /** Reef decoration of a later chunk can also lie over ore this field placed in a neighbour, so each chunk puts back the ore round its edge. */
        private static void restoreSpilledOre(WorldGenLevel level, ChunkPos chunk, VentLayout.Plan plan, VentLayout.Site site) {
            BlockPos.MutableBlockPos pos = new BlockPos.MutableBlockPos();
            for (VentLayout.OreSpot spot : plan.ores()) {
                int x = site.x() + spot.dx();
                int z = site.z() + spot.dz();
                boolean near = Math.abs((x >> 4) - chunk.x) <= 1 && Math.abs((z >> 4) - chunk.z) <= 1;
                Block ore = oreBlock(spot.ore());
                pos.set(x, floorTop() + spot.dy(), z);
                if (near && ore != null && !level.getBlockState(pos).is(ore) && takesOre(level.getBlockState(pos))) {
                    level.setBlock(pos, ore.defaultBlockState(), 2);
                }
            }
        }

        private static boolean isWaterPlant(BlockState state) {
            return state.is(Blocks.KELP) || state.is(Blocks.KELP_PLANT) || state.is(Blocks.SEAGRASS) || state.is(Blocks.TALL_SEAGRASS);
        }

        /** Plants stay on the floor where the clearing has thinned out, the more of them the farther from the field's middle. */
        private static boolean keepsPlants(double away, RandomSource random) {
            return away > PLACE_RADIUS - PLANT_FADE && random.nextDouble() > (PLACE_RADIUS - away) / PLANT_FADE;
        }

        private static RandomSource columnRandom(int x, int z) {
            return RandomSource.create(VentLayout.mix(((long) x << 32) ^ (z & 0xffffffffL)));
        }

        private static boolean placeIn(WorldGenLevel level, ChunkPos chunk, VentLayout.Site site, VentLayout.Plan plan) {
            boolean placed = false;
            for (int x = chunk.getMinBlockX(); x <= chunk.getMaxBlockX(); x++) {
                for (int z = chunk.getMinBlockZ(); z <= chunk.getMaxBlockZ(); z++) {
                    int dx = x - site.x();
                    int dz = z - site.z();
                    double away = Math.hypot(dx, dz);
                    if (away <= PLACE_RADIUS) {
                        placed |= placeColumn(level, plan, x, z, dx, dz, away);
                    }
                }
            }
            return placed;
        }

        private static boolean placeColumn(WorldGenLevel level, VentLayout.Plan plan, int x, int z, int dx, int dz, double away) {
            int floor = floorY(level, x, z);
            if (floor == Integer.MIN_VALUE) {
                return false;
            }
            BlockPos.MutableBlockPos pos = new BlockPos.MutableBlockPos(x, floor, z);
            RandomSource random = columnRandom(x, z);
            clearPlants(level, pos, away, random);
            if (away <= VentLayout.FLAT_RADIUS) {
                floor = levelFloor(level, pos, floor);
            }
            boolean nearOre = plan.nearOre(dx, dz, VentLayout.ORE_CLEARANCE);
            scorch(level, plan, pos, dx, dz, nearOre, random);
            int rock = plan.rockHeight(dx, dz);
            if (rock > 0) {
                raiseRock(level, plan, pos, floor, dx, dz, rock, nearOre, random);
            }
            for (VentLayout.OreSpot spot : plan.ores()) {
                if (spot.dx() == dx && spot.dz() == dz) {
                    Block ore = oreBlock(spot.ore());
                    pos.setY(floor + spot.dy());
                    if (ore != null && takesOre(level.getBlockState(pos))) {
                        level.setBlock(pos, ore.defaultBlockState(), 2);
                    }
                }
            }
            return true;
        }

        /** The hollow is flat at the layout's floor: a hump of stone left on it is levelled off and a dip filled, so every spot is where the plan has it. */
        private static int levelFloor(WorldGenLevel level, BlockPos.MutableBlockPos pos, int floor) {
            int top = floorTop();
            for (int y = floor; y > top; y--) {
                pos.setY(y);
                level.setBlock(pos, Blocks.WATER.defaultBlockState(), 2);
            }
            for (int y = floor + 1; y <= top; y++) {
                pos.setY(y);
                level.setBlock(pos, Blocks.SAND.defaultBlockState(), 2);
            }
            pos.setY(top);
            return top;
        }

        /** A vent floor is bare: kelp, seagrass and coral go from the hollow, thinning out toward its slope. */
        private static void clearPlants(WorldGenLevel level, BlockPos.MutableBlockPos pos, double away, RandomSource random) {
            if (keepsPlants(away, random)) {
                return;
            }
            int floor = pos.getY();
            for (int y = floor + 1; y <= floor + PLANT_HEIGHT; y++) {
                pos.setY(y);
                BlockState state = level.getBlockState(pos);
                if (isPlant(level, pos, state)) {
                    level.setBlock(pos, Blocks.WATER.defaultBlockState(), 2);
                }
            }
            pos.setY(floor);
        }

        private static boolean isPlant(WorldGenLevel level, BlockPos pos, BlockState state) {
            if (state.isAir() || state.is(Blocks.WATER)) {
                return false;
            }
            return state.is(BlockTags.CORAL_BLOCKS) || state.getCollisionShape(level, pos).isEmpty();
        }

        /** The floor of the field: scorched rock of several kinds well past the chimneys, thinning into blobs, with seams of magma. */
        private static void scorch(WorldGenLevel level, VentLayout.Plan plan, BlockPos pos, int dx, int dz, boolean nearOre, RandomSource random) {
            BlockState ground = level.getBlockState(pos);
            if (!(isLooseGround(ground) || ground.is(BlockTags.BASE_STONE_OVERWORLD)) || !plan.scorch().covers(dx, dz)) {
                return;
            }
            boolean magma = plan.scorch().seam(dx, dz) && !nearOre;
            level.setBlock(pos, magma ? Blocks.MAGMA_BLOCK.defaultBlockState() : scorchBlock(pos.getX(), pos.getZ(), random), 2);
        }

        private static BlockState scorchBlock(int x, int z, RandomSource random) {
            int patch = (int) Math.floorMod(VentLayout.mix(((long) (x >> 1) << 32) ^ ((z >> 1) & 0xffffffffL)), 100L);
            int roll = random.nextInt(100) < 18 ? random.nextInt(100) : patch;
            Block block = roll < 30 ? Blocks.BASALT : roll < 55 ? Blocks.BLACKSTONE : roll < 70 ? Blocks.SMOOTH_BASALT : roll < 82 ? Blocks.TUFF
                    : roll < 94 ? Blocks.DEEPSLATE : Blocks.POLISHED_BLACKSTONE;
            return block.defaultBlockState();
        }

        private static void raiseRock(WorldGenLevel level, VentLayout.Plan plan, BlockPos.MutableBlockPos pos, int floor, int dx, int dz, int rock,
                                      boolean nearOre, RandomSource random) {
            VentLayout.Chimney owner = null;
            for (VentLayout.Chimney chimney : plan.chimneys()) {
                if (chimney.rockHeight(dx, dz) == rock && (owner == null || chimney.height() > owner.height())) {
                    owner = chimney;
                }
            }
            for (int k = 0; k < rock; k++) {
                pos.setY(floor + 1 + k);
                if (!isOpen(level, pos)) {
                    break;
                }
                level.setBlock(pos, rockBlock(owner, dx, dz, k, k == rock - 1, nearOre, random), 2);
            }
            pos.setY(floor);
        }

        private static BlockState rockBlock(@Nullable VentLayout.Chimney owner, int dx, int dz, int layer, boolean top, boolean nearOre, RandomSource random) {
            if (top && owner != null && owner.top() != VentLayout.Top.BROKEN && layer == owner.height() - 1) {
                boolean tip = dx == owner.tipX() && dz == owner.tipZ();
                if (owner.top() == VentLayout.Top.CORE && dx == 0 && dz == 0) {
                    return CORE.get().defaultBlockState();
                }
                if (owner.top() == VentLayout.Top.SMOKER && tip) {
                    return NOZZLE.get().defaultBlockState();
                }
                return Blocks.MAGMA_BLOCK.defaultBlockState();
            }
            boolean tall = owner != null && owner.height() >= 8;
            int roll = random.nextInt(100);
            if (tall && layer >= 2 && roll < 5 && !nearOre) {
                return Blocks.MAGMA_BLOCK.defaultBlockState();
            }
            if (owner == null) {
                return (roll < 45 ? Blocks.TUFF : roll < 70 ? Blocks.SMOOTH_BASALT : Blocks.BLACKSTONE).defaultBlockState();
            }
            Block block = roll < 30 ? Blocks.SMOOTH_BASALT : roll < 62 ? Blocks.BASALT : roll < 90 ? Blocks.BLACKSTONE : Blocks.DEEPSLATE;
            return block.defaultBlockState();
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

        private static boolean isOpen(WorldGenLevel level, BlockPos pos) {
            BlockState state = level.getBlockState(pos);
            return state.is(Blocks.WATER) || state.isAir() || state.canBeReplaced() || isPlant(level, pos, state);
        }

        private static boolean canReplace(BlockState state) {
            return isLooseGround(state) || isScorched(state) || state.is(SeaSediment.RICH_BLOCK.get()) || state.is(BlockTags.BASE_STONE_OVERWORLD);
        }

        private static boolean takesOre(BlockState state) {
            return canReplace(state) || state.is(Blocks.MAGMA_BLOCK) || isReefGrowth(state);
        }

        /** A coral or sponge block the reef decoration left in a spot of the plan: the ore takes its place. */
        private static boolean isReefGrowth(BlockState state) {
            String path = BuiltInRegistries.BLOCK.getKey(state.getBlock()).getPath();
            return state.is(BlockTags.CORAL_BLOCKS) || state.is(BlockTags.CORALS) || state.is(BlockTags.WALL_CORALS)
                    || path.contains("coral") || path.contains("sponge");
        }

        private static boolean isScorched(BlockState state) {
            return state.is(Blocks.BLACKSTONE) || state.is(Blocks.BASALT) || state.is(Blocks.SMOOTH_BASALT) || state.is(Blocks.TUFF)
                    || state.is(Blocks.DEEPSLATE) || state.is(Blocks.POLISHED_BLACKSTONE);
        }

        private static boolean isLooseGround(BlockState state) {
            return state.is(BlockTags.SAND) || state.is(Blocks.GRAVEL) || state.is(Blocks.CLAY);
        }
    }
}
