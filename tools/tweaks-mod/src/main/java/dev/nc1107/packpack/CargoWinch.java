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
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.item.BlockItem;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.TooltipFlag;
import net.minecraft.world.item.context.BlockPlaceContext;
import net.minecraft.world.level.Level;
import net.minecraft.world.level.block.BaseEntityBlock;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.RenderShape;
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
import net.minecraft.world.level.material.MapColor;
import net.minecraft.world.phys.BlockHitResult;
import net.neoforged.bus.api.IEventBus;
import net.neoforged.neoforge.registries.DeferredBlock;
import net.neoforged.neoforge.registries.DeferredHolder;
import net.neoforged.neoforge.registries.DeferredItem;
import net.neoforged.neoforge.registries.DeferredRegister;

import java.util.List;

/**
 * A winch for a diver's haul, sold by the Council's fabricator. It is fitted inside the hull with its drum facing out
 * through it, and a chest (or any container) against another of its sides. Loose items floating in its zone
 * ({@link WinchRule}) are reeled into the containers beside it; the hull is not opened, and nothing but items passes.
 * A bare-handed click switches it off and on.
 */
public final class CargoWinch {
    private static final DeferredRegister.Blocks BLOCKS = DeferredRegister.createBlocks(PackPackTweaks.MOD_ID);
    private static final DeferredRegister<BlockEntityType<?>> BLOCK_ENTITIES =
            DeferredRegister.create(Registries.BLOCK_ENTITY_TYPE, PackPackTweaks.MOD_ID);

    public static final DeferredBlock<WinchBlock> BLOCK = BLOCKS.register("cargo_winch", () -> new WinchBlock(
            BlockBehaviour.Properties.of()
                    .mapColor(MapColor.COLOR_BLACK)
                    .strength(4.0f, 1200.0f)
                    .sound(SoundType.METAL)));

    public static final DeferredItem<BlockItem> ITEM = PackPackItems.ITEMS.register("cargo_winch",
            () -> new WinchItem(BLOCK.get(), new Item.Properties()));

    @SuppressWarnings("DataFlowIssue")
    public static final DeferredHolder<BlockEntityType<?>, BlockEntityType<CargoWinchBlockEntity>> BLOCK_ENTITY =
            BLOCK_ENTITIES.register("cargo_winch", () -> BlockEntityType.Builder.of(CargoWinchBlockEntity::new, BLOCK.get()).build(null));

    private CargoWinch() {
    }

    public static void register(IEventBus modBus) {
        BLOCKS.register(modBus);
        BLOCK_ENTITIES.register(modBus);
    }

    static final class WinchItem extends BlockItem {
        WinchItem(Block block, Properties properties) {
            super(block, properties);
        }

        @Override
        public void appendHoverText(ItemStack stack, TooltipContext context, List<Component> lines, TooltipFlag flag) {
            lines.add(Component.translatable("item.packpack_tweaks.cargo_winch.tooltip.reels",
                    (int) WinchRule.FAR, (int) WinchRule.RADIUS, (int) WinchRule.stacksPerSecond()).withStyle(ChatFormatting.GRAY));
            lines.add(Component.translatable("item.packpack_tweaks.cargo_winch.tooltip.mount").withStyle(ChatFormatting.GRAY));
            lines.add(Component.translatable("item.packpack_tweaks.cargo_winch.tooltip.switch").withStyle(ChatFormatting.GRAY));
        }
    }

    public static final class WinchBlock extends BaseEntityBlock {
        public static final MapCodec<WinchBlock> CODEC = simpleCodec(WinchBlock::new);
        public static final DirectionProperty FACING = BlockStateProperties.FACING;
        public static final BooleanProperty ON = BooleanProperty.create("on");

        WinchBlock(Properties properties) {
            super(properties);
            registerDefaultState(stateDefinition.any().setValue(FACING, Direction.NORTH).setValue(ON, true));
        }

        @Override
        protected MapCodec<? extends BaseEntityBlock> codec() {
            return CODEC;
        }

        @Override
        protected void createBlockStateDefinition(StateDefinition.Builder<Block, BlockState> builder) {
            builder.add(FACING, ON);
        }

        /** The drum faces into the hull wall the winch is set against, which is the way it reels. */
        @Override
        public BlockState getStateForPlacement(BlockPlaceContext context) {
            return defaultBlockState().setValue(FACING, context.getClickedFace().getOpposite());
        }

        @Override
        protected RenderShape getRenderShape(BlockState state) {
            return RenderShape.MODEL;
        }

        @Override
        public BlockEntity newBlockEntity(BlockPos pos, BlockState state) {
            return new CargoWinchBlockEntity(pos, state);
        }

        @Override
        public <T extends BlockEntity> BlockEntityTicker<T> getTicker(Level level, BlockState state, BlockEntityType<T> type) {
            if (level.isClientSide || type != BLOCK_ENTITY.get()) {
                return null;
            }
            return (l, p, s, be) -> ((CargoWinchBlockEntity) be).serverTick((ServerLevel) l);
        }

        @Override
        protected ItemInteractionResult useItemOn(ItemStack stack, BlockState state, Level level, BlockPos pos, Player player,
                                                  net.minecraft.world.InteractionHand hand, BlockHitResult hit) {
            return stack.isEmpty() ? ItemInteractionResult.PASS_TO_DEFAULT_BLOCK_INTERACTION : ItemInteractionResult.SKIP_DEFAULT_BLOCK_INTERACTION;
        }

        @Override
        protected InteractionResult useWithoutItem(BlockState state, Level level, BlockPos pos, Player player, BlockHitResult hit) {
            if (!level.isClientSide) {
                boolean on = !state.getValue(ON);
                level.setBlock(pos, state.setValue(ON, on), Block.UPDATE_ALL);
                level.playSound(null, pos, SoundEvents.LEVER_CLICK, SoundSource.BLOCKS, 0.4f, on ? 1.2f : 0.9f);
                player.displayClientMessage(Component.translatable("message.packpack_tweaks.winch." + (on ? "on" : "off")), true);
            }
            return InteractionResult.sidedSuccess(level.isClientSide);
        }
    }
}
