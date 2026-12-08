package dev.nc1107.packpack;

import dev.ryanhcode.sable.api.block.BlockWithSubLevelCollisionCallback;
import dev.ryanhcode.sable.api.physics.callback.BlockSubLevelCollisionCallback;
import com.mojang.serialization.MapCodec;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.world.item.context.BlockPlaceContext;
import net.minecraft.world.level.BlockGetter;
import net.minecraft.world.level.LevelAccessor;
import net.minecraft.world.level.block.HorizontalDirectionalBlock;
import net.minecraft.world.level.block.SimpleWaterloggedBlock;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.block.state.StateDefinition;
import net.minecraft.world.level.block.state.properties.BlockStateProperties;
import net.minecraft.world.level.material.FluidState;
import net.minecraft.world.level.material.Fluids;
import net.minecraft.world.phys.shapes.CollisionContext;
import net.minecraft.world.phys.shapes.Shapes;
import net.minecraft.world.phys.shapes.VoxelShape;
import net.minecraft.sounds.SoundEvents;
import net.minecraft.tags.FluidTags;
import net.minecraft.world.item.BlockItem;
import net.minecraft.world.item.DoubleHighBlockItem;
import net.minecraft.world.item.Item;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.DoorBlock;
import net.minecraft.world.level.block.SoundType;
import net.minecraft.world.level.block.TransparentBlock;
import net.minecraft.world.level.block.TrapDoorBlock;
import net.minecraft.world.level.block.state.BlockBehaviour;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.block.state.properties.BlockSetType;
import net.minecraft.world.level.material.FluidState;
import net.minecraft.world.level.material.PushReaction;
import net.minecraft.world.level.material.MapColor;
import net.neoforged.bus.api.IEventBus;
import net.neoforged.neoforge.registries.DeferredBlock;
import net.neoforged.neoforge.registries.DeferredItem;
import net.neoforged.neoforge.registries.DeferredRegister;

/**
 * The start sub's hull and windows, made by the civilisation that built the domes and rated for the
 * deep by Deep Seas (config/submarine_hull.json). They drop nothing when broken, so the start sub
 * can't be stripped for deep-rated plating: expanding it takes plating found in the cities.
 * Very hard rather than unbreakable, because the sub has to assemble into a Sable ship later.
 */
public final class RelicBlocks {
    private static final DeferredRegister.Blocks BLOCKS = DeferredRegister.createBlocks(PackPackTweaks.MOD_ID);

    /** Obsidian-hard, so breaking it by accident is unlikely and on purpose is slow. */
    private static final float HARDNESS = 50.0f;
    private static final float BLAST_RESISTANCE = 1200.0f;

    public static final DeferredBlock<Block> RELIC_HULL = BLOCKS.register("relic_hull", () -> new HullBlock(
        BlockBehaviour.Properties.of()
            .mapColor(MapColor.COLOR_BLACK)
            .strength(HARDNESS, BLAST_RESISTANCE)
            .requiresCorrectToolForDrops()
            .sound(SoundType.NETHERITE_BLOCK)
            .noLootTable()));

    public static final DeferredBlock<TransparentBlock> RELIC_GLASS = BLOCKS.register("relic_glass", () -> new GlassBlock(
        BlockBehaviour.Properties.of()
            .mapColor(MapColor.COLOR_CYAN)
            .strength(HARDNESS, BLAST_RESISTANCE)
            .sound(SoundType.GLASS)
            .noOcclusion()
            .isValidSpawn((state, level, pos, type) -> false)
            .isRedstoneConductor((state, level, pos) -> false)
            .isSuffocating((state, level, pos) -> false)
            .isViewBlocking((state, level, pos) -> false)
            .noLootTable()));

    /** Opens by hand like a wooden door, sounds like an iron one: the relic door and the start sub's hatches. */
    public static final BlockSetType RELIC_SET = BlockSetType.register(new BlockSetType("packpack_tweaks_relic", true, false, false,
            BlockSetType.PressurePlateSensitivity.MOBS, SoundType.NETHERITE_BLOCK, SoundEvents.IRON_DOOR_CLOSE, SoundEvents.IRON_DOOR_OPEN,
            SoundEvents.IRON_TRAPDOOR_CLOSE, SoundEvents.IRON_TRAPDOOR_OPEN, SoundEvents.METAL_PRESSURE_PLATE_CLICK_OFF,
            SoundEvents.METAL_PRESSURE_PLATE_CLICK_ON, SoundEvents.STONE_BUTTON_CLICK_OFF, SoundEvents.STONE_BUTTON_CLICK_ON));

    /** Rated for the deep like the hull: a wooden door gives way at about 49 m, cracking the hull it is part of. */
    public static final DeferredBlock<DoorBlock> RELIC_DOOR = BLOCKS.register("relic_door", () -> new DoorPanel(RELIC_SET,
        BlockBehaviour.Properties.of()
            .mapColor(MapColor.COLOR_BLACK)
            .strength(HARDNESS, BLAST_RESISTANCE)
            .requiresCorrectToolForDrops()
            .sound(SoundType.NETHERITE_BLOCK)
            .noOcclusion()
            .pushReaction(PushReaction.DESTROY)
            .noLootTable()));

    /**
     * The hatches of the start sub's sail, rated for the deep like the hull: shut, a hatch is part of the pressure hull
     * between the lock and the sea or the cabin, and a wooden trapdoor there would crack at 200 m.
     */
    public static final DeferredBlock<TrapDoorBlock> RELIC_HATCH = BLOCKS.register("relic_hatch", () -> new HatchPanel(RELIC_SET,
        BlockBehaviour.Properties.of()
            .mapColor(MapColor.COLOR_BLACK)
            .strength(HARDNESS, BLAST_RESISTANCE)
            .requiresCorrectToolForDrops()
            .sound(SoundType.NETHERITE_BLOCK)
            .noOcclusion()
            .isValidSpawn((state, level, pos, type) -> false)
            .noLootTable()));

    /**
     * Where a propeller of the start sub's screw goes: a faint glowing outline on the transom that a propeller placed
     * against the transom simply replaces. It has no collision and no hit box, so clicks go through it to the hull.
     */
    public static final DeferredBlock<PropellerMark> PROPELLER_MARK = BLOCKS.register("propeller_mark", () -> new PropellerMark(
        BlockBehaviour.Properties.of()
            .mapColor(MapColor.COLOR_CYAN)
            .strength(-1.0f, 3600000.0f)
            .replaceable()
            .noCollission()
            .noOcclusion()
            .lightLevel(state -> PropellerMark.GLOW)
            .pushReaction(PushReaction.DESTROY)
            .isValidSpawn((state, level, pos, type) -> false)
            .isRedstoneConductor((state, level, pos) -> false)
            .isSuffocating((state, level, pos) -> false)
            .isViewBlocking((state, level, pos) -> false)
            .noLootTable()));

    public static final DeferredItem<BlockItem> PROPELLER_MARK_ITEM = PackPackItems.ITEMS.registerSimpleBlockItem(PROPELLER_MARK, new Item.Properties());

    public static final DeferredItem<BlockItem> RELIC_HULL_ITEM = PackPackItems.ITEMS.registerSimpleBlockItem(RELIC_HULL, new Item.Properties());
    public static final DeferredItem<BlockItem> RELIC_GLASS_ITEM = PackPackItems.ITEMS.registerSimpleBlockItem(RELIC_GLASS, new Item.Properties());
    public static final DeferredItem<DoubleHighBlockItem> RELIC_DOOR_ITEM = PackPackItems.ITEMS.register("relic_door",
        () -> new DoubleHighBlockItem(RELIC_DOOR.get(), new Item.Properties()));
    public static final DeferredItem<BlockItem> RELIC_HATCH_ITEM = PackPackItems.ITEMS.registerSimpleBlockItem(RELIC_HATCH, new Item.Properties());

    private RelicBlocks() {
    }

    public static void register(IEventBus modBus) {
        BLOCKS.register(modBus);
    }

    /** The plating reports its hits to the ship telemetry's contact log (tools/tweaks-mod README). */
    private static final class HullBlock extends Block implements BlockWithSubLevelCollisionCallback {
        HullBlock(Properties properties) {
            super(properties);
        }

        @Override
        public BlockSubLevelCollisionCallback sable$getCallback() {
            return ContactLog.CALLBACK;
        }
    }

    private static final class GlassBlock extends TransparentBlock implements BlockWithSubLevelCollisionCallback {
        GlassBlock(Properties properties) {
            super(properties);
        }

        /**
         * The sea against the glass drew a water face at the sea's own light level, a dark film over the whole window
         * seen from the cabin. Without it the cabin sees through to the underwater fog (UnderSeaFog), as a swimmer
         * does; from the water side there is no face to miss.
         */
        @Override
        public boolean shouldHideAdjacentFluidFace(BlockState state, Direction selfFace, FluidState adjacentFluid) {
            return adjacentFluid.is(FluidTags.WATER) || super.shouldHideAdjacentFluidFace(state, selfFace, adjacentFluid);
        }

        @Override
        public BlockSubLevelCollisionCallback sable$getCallback() {
            return ContactLog.CALLBACK;
        }
    }

    public static final class PropellerMark extends HorizontalDirectionalBlock implements SimpleWaterloggedBlock {
        /** Enough to show the marks in the dark at the sea floor without lighting the transom up. */
        static final int GLOW = 6;
        private static final MapCodec<PropellerMark> CODEC = simpleCodec(PropellerMark::new);

        PropellerMark(Properties properties) {
            super(properties);
            registerDefaultState(stateDefinition.any().setValue(FACING, Direction.NORTH).setValue(BlockStateProperties.WATERLOGGED, false));
        }

        @Override
        protected MapCodec<? extends HorizontalDirectionalBlock> codec() {
            return CODEC;
        }

        @Override
        protected void createBlockStateDefinition(StateDefinition.Builder<Block, BlockState> builder) {
            builder.add(FACING, BlockStateProperties.WATERLOGGED);
        }

        @Override
        public BlockState getStateForPlacement(BlockPlaceContext context) {
            return defaultBlockState().setValue(FACING, context.getClickedFace().getAxis().isHorizontal()
                            ? context.getClickedFace() : context.getHorizontalDirection().getOpposite())
                    .setValue(BlockStateProperties.WATERLOGGED, context.getLevel().getFluidState(context.getClickedPos()).is(Fluids.WATER));
        }

        @Override
        protected VoxelShape getShape(BlockState state, BlockGetter level, BlockPos pos, CollisionContext context) {
            return Shapes.empty();
        }

        @Override
        protected FluidState getFluidState(BlockState state) {
            return state.getValue(BlockStateProperties.WATERLOGGED) ? Fluids.WATER.getSource(false) : super.getFluidState(state);
        }

        @Override
        protected BlockState updateShape(BlockState state, Direction direction, BlockState neighbor, LevelAccessor level, BlockPos pos, BlockPos neighborPos) {
            if (state.getValue(BlockStateProperties.WATERLOGGED)) {
                level.scheduleTick(pos, Fluids.WATER, Fluids.WATER.getTickDelay(level));
            }
            return super.updateShape(state, direction, neighbor, level, pos, neighborPos);
        }
    }

    private static final class DoorPanel extends DoorBlock implements BlockWithSubLevelCollisionCallback {
        DoorPanel(BlockSetType type, Properties properties) {
            super(type, properties);
        }

        @Override
        public BlockSubLevelCollisionCallback sable$getCallback() {
            return ContactLog.CALLBACK;
        }
    }

    private static final class HatchPanel extends TrapDoorBlock implements BlockWithSubLevelCollisionCallback {
        HatchPanel(BlockSetType type, Properties properties) {
            super(type, properties);
        }

        @Override
        public BlockSubLevelCollisionCallback sable$getCallback() {
            return ContactLog.CALLBACK;
        }
    }
}
