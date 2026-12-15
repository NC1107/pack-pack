package dev.nc1107.packpack;

import com.mojang.serialization.MapCodec;
import net.minecraft.ChatFormatting;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.core.registries.Registries;
import net.minecraft.network.chat.Component;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.sounds.SoundEvents;
import net.minecraft.sounds.SoundSource;
import net.minecraft.world.InteractionResult;
import net.minecraft.world.ItemInteractionResult;
import net.minecraft.world.entity.EntityType;
import net.minecraft.world.entity.MobCategory;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.item.BlockItem;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.TooltipFlag;
import net.minecraft.world.item.context.BlockPlaceContext;
import net.minecraft.world.level.BlockGetter;
import net.minecraft.world.level.Level;
import net.minecraft.world.level.LevelAccessor;
import net.minecraft.world.level.block.BaseEntityBlock;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.RenderShape;
import net.minecraft.world.level.block.SimpleWaterloggedBlock;
import net.minecraft.world.level.block.SoundType;
import net.minecraft.world.level.block.entity.BlockEntity;
import net.minecraft.world.level.block.entity.BlockEntityTicker;
import net.minecraft.world.level.block.entity.BlockEntityType;
import net.minecraft.world.level.block.state.BlockBehaviour;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.block.state.StateDefinition;
import net.minecraft.world.level.block.state.properties.BlockStateProperties;
import net.minecraft.world.level.block.state.properties.BooleanProperty;
import net.minecraft.world.level.block.state.properties.DirectionProperty;
import net.minecraft.world.level.material.FluidState;
import net.minecraft.world.level.material.Fluids;
import net.minecraft.world.level.material.MapColor;
import net.minecraft.world.level.pathfinder.PathComputationType;
import net.minecraft.world.phys.BlockHitResult;
import net.minecraft.world.phys.shapes.CollisionContext;
import net.minecraft.world.phys.shapes.Shapes;
import net.minecraft.world.phys.shapes.VoxelShape;
import net.neoforged.bus.api.IEventBus;
import net.neoforged.neoforge.registries.DeferredBlock;
import net.neoforged.neoforge.registries.DeferredHolder;
import net.neoforged.neoforge.registries.DeferredItem;
import net.neoforged.neoforge.registries.DeferredRegister;

import java.util.List;

/**
 * A searchlight for the sub's hull, sold by the Council's fabricator. Placed on the hull it lights the sea along its lens's
 * line to the first solid surface, so night and the deep are easier to read; a bare-handed click switches it on and off. The light is a string of world-side
 * beam entities ({@link SearchlightRule} says why a light block would not do), so the lamp itself leaves nothing in the
 * world that could outlast it.
 */
public final class HullSearchlight {
    private static final DeferredRegister.Blocks BLOCKS = DeferredRegister.createBlocks(PackPackTweaks.MOD_ID);
    private static final DeferredRegister<BlockEntityType<?>> BLOCK_ENTITIES =
            DeferredRegister.create(Registries.BLOCK_ENTITY_TYPE, PackPackTweaks.MOD_ID);
    private static final DeferredRegister<EntityType<?>> ENTITIES = DeferredRegister.create(Registries.ENTITY_TYPE, PackPackTweaks.MOD_ID);

    /** The lamp's housing glows a little while it is on, so it can be told on from off from inside the sub too. */
    private static final int HOUSING_GLOW = 8;

    public static final DeferredBlock<SearchlightBlock> BLOCK = BLOCKS.register("hull_searchlight", () -> new SearchlightBlock(
            BlockBehaviour.Properties.of()
                    .mapColor(MapColor.COLOR_BLACK)
                    .strength(3.0f, 1200.0f)
                    .sound(SoundType.METAL)
                    .noOcclusion()
                    .lightLevel(state -> state.getValue(SearchlightBlock.LIT) ? HOUSING_GLOW : 0)));

    public static final DeferredItem<BlockItem> ITEM = PackPackItems.ITEMS.register("hull_searchlight",
            () -> new SearchlightItem(BLOCK.get(), new Item.Properties()));

    @SuppressWarnings("DataFlowIssue")
    public static final DeferredHolder<BlockEntityType<?>, BlockEntityType<SearchlightBlockEntity>> BLOCK_ENTITY =
            BLOCK_ENTITIES.register("hull_searchlight", () -> BlockEntityType.Builder.of(SearchlightBlockEntity::new, BLOCK.get()).build(null));

    public static final DeferredHolder<EntityType<?>, EntityType<SearchlightBeam>> BEAM = ENTITIES.register("searchlight_beam",
            () -> EntityType.Builder.<SearchlightBeam>of(SearchlightBeam::new, MobCategory.MISC)
                    .sized(0.1f, 0.1f).clientTrackingRange(8).updateInterval(SearchlightRule.REFRESH_TICKS).noSave().noSummon().fireImmune()
                    .build("searchlight_beam"));

    private HullSearchlight() {
    }

    public static void register(IEventBus modBus) {
        BLOCKS.register(modBus);
        BLOCK_ENTITIES.register(modBus);
        ENTITIES.register(modBus);
    }

    static final class SearchlightItem extends BlockItem {
        SearchlightItem(Block block, Properties properties) {
            super(block, properties);
        }

        @Override
        public void appendHoverText(ItemStack stack, TooltipContext context, List<Component> lines, TooltipFlag flag) {
            for (String key : List.of("lights", "mount", "switch")) {
                lines.add(Component.translatable("item.packpack_tweaks.hull_searchlight.tooltip." + key).withStyle(ChatFormatting.GRAY));
            }
        }
    }

    public static final class SearchlightBlock extends BaseEntityBlock implements SimpleWaterloggedBlock {
        public static final MapCodec<SearchlightBlock> CODEC = simpleCodec(SearchlightBlock::new);
        public static final DirectionProperty FACING = BlockStateProperties.FACING;
        public static final BooleanProperty LIT = BlockStateProperties.LIT;
        public static final BooleanProperty WATERLOGGED = BlockStateProperties.WATERLOGGED;
        private static final VoxelShape[] SHAPES = shapes();

        SearchlightBlock(Properties properties) {
            super(properties);
            registerDefaultState(stateDefinition.any().setValue(FACING, Direction.UP).setValue(LIT, true).setValue(WATERLOGGED, false));
        }

        /** The mounting plate, the housing and the lens, drawn with the lens up and turned to every facing. */
        private static VoxelShape[] shapes() {
            double[][] parts = {{2, 0, 2, 14, 2, 14}, {4, 2, 4, 12, 7, 12}, {5, 7, 5, 11, 9, 11}};
            VoxelShape[] shapes = new VoxelShape[Direction.values().length];
            for (Direction facing : Direction.values()) {
                VoxelShape shape = Shapes.empty();
                for (double[] p : parts) {
                    double[] low = turn(facing, p[0], p[1], p[2]);
                    double[] high = turn(facing, p[3], p[4], p[5]);
                    shape = Shapes.or(shape, Block.box(Math.min(low[0], high[0]), Math.min(low[1], high[1]), Math.min(low[2], high[2]),
                            Math.max(low[0], high[0]), Math.max(low[1], high[1]), Math.max(low[2], high[2])));
                }
                shapes[facing.ordinal()] = shape;
            }
            return shapes;
        }

        private static double[] turn(Direction facing, double x, double y, double z) {
            return switch (facing) {
                case UP -> new double[] {x, y, z};
                case DOWN -> new double[] {x, 16 - y, z};
                case NORTH -> new double[] {x, z, 16 - y};
                case SOUTH -> new double[] {x, 16 - z, y};
                case EAST -> new double[] {y, x, z};
                case WEST -> new double[] {16 - y, x, z};
            };
        }

        @Override
        protected MapCodec<? extends BaseEntityBlock> codec() {
            return CODEC;
        }

        @Override
        protected void createBlockStateDefinition(StateDefinition.Builder<Block, BlockState> builder) {
            builder.add(FACING, LIT, WATERLOGGED);
        }

        /**
         * The lens looks away from the face it is mounted on. A lamp is never set waterlogged: one set in the sea before the
         * launch would carry a source of water into the ship's plot, where it spreads into the air around the hull.
         */
        @Override
        public BlockState getStateForPlacement(BlockPlaceContext context) {
            return defaultBlockState().setValue(FACING, context.getClickedFace());
        }

        @Override
        protected VoxelShape getShape(BlockState state, BlockGetter level, BlockPos pos, CollisionContext context) {
            return SHAPES[state.getValue(FACING).ordinal()];
        }

        @Override
        protected RenderShape getRenderShape(BlockState state) {
            return RenderShape.MODEL;
        }

        @Override
        protected FluidState getFluidState(BlockState state) {
            return state.getValue(WATERLOGGED) ? Fluids.WATER.getSource(false) : super.getFluidState(state);
        }

        @Override
        protected BlockState updateShape(BlockState state, Direction direction, BlockState neighbour, LevelAccessor level, BlockPos pos, BlockPos neighbourPos) {
            if (state.getValue(WATERLOGGED)) {
                level.scheduleTick(pos, Fluids.WATER, Fluids.WATER.getTickDelay(level));
            }
            return super.updateShape(state, direction, neighbour, level, pos, neighbourPos);
        }

        @Override
        protected boolean isPathfindable(BlockState state, PathComputationType type) {
            return false;
        }

        @Override
        public BlockEntity newBlockEntity(BlockPos pos, BlockState state) {
            return new SearchlightBlockEntity(pos, state);
        }

        @Override
        public <T extends BlockEntity> BlockEntityTicker<T> getTicker(Level level, BlockState state, BlockEntityType<T> type) {
            if (level.isClientSide || type != BLOCK_ENTITY.get()) {
                return null;
            }
            return (l, p, s, be) -> ((SearchlightBlockEntity) be).serverTick((ServerLevel) l);
        }

        /** A hand with something in it places it against the lamp instead of switching it. */
        @Override
        protected ItemInteractionResult useItemOn(ItemStack stack, BlockState state, Level level, BlockPos pos, Player player,
                                                  net.minecraft.world.InteractionHand hand, BlockHitResult hit) {
            return stack.isEmpty() ? ItemInteractionResult.PASS_TO_DEFAULT_BLOCK_INTERACTION : ItemInteractionResult.SKIP_DEFAULT_BLOCK_INTERACTION;
        }

        @Override
        protected InteractionResult useWithoutItem(BlockState state, Level level, BlockPos pos, Player player, BlockHitResult hit) {
            if (!level.isClientSide) {
                boolean on = !state.getValue(LIT);
                level.setBlock(pos, state.setValue(LIT, on), Block.UPDATE_ALL);
                level.playSound(null, pos, SoundEvents.LEVER_CLICK, SoundSource.BLOCKS, 0.4f, on ? 1.2f : 0.9f);
                player.displayClientMessage(Component.translatable("message.packpack_tweaks.searchlight." + (on ? "on" : "off")), true);
            }
            return InteractionResult.sidedSuccess(level.isClientSide);
        }
    }
}
