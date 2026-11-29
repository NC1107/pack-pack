package dev.nc1107.packpack;

import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.network.chat.Component;
import net.minecraft.sounds.SoundEvents;
import net.minecraft.sounds.SoundSource;
import net.minecraft.world.InteractionHand;
import net.minecraft.world.InteractionResult;
import net.minecraft.world.ItemInteractionResult;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.item.BlockItem;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.context.BlockPlaceContext;
import net.minecraft.world.level.BlockGetter;
import net.minecraft.world.level.Level;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.HorizontalDirectionalBlock;
import net.minecraft.world.level.block.SoundType;
import net.minecraft.world.level.block.TransparentBlock;
import net.minecraft.world.level.block.state.BlockBehaviour;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.block.state.StateDefinition;
import net.minecraft.world.level.material.MapColor;
import net.minecraft.world.phys.BlockHitResult;
import net.minecraft.world.phys.Vec3;
import net.neoforged.bus.api.IEventBus;
import net.neoforged.neoforge.registries.DeferredBlock;
import net.neoforged.neoforge.registries.DeferredItem;
import net.neoforged.neoforge.registries.DeferredRegister;

import com.mojang.serialization.MapCodec;

/**
 * The domes' shell and their way in. Dome glass only gives to a netherite-grade pickaxe, so in
 * chapter 1 the council airlock is the only way into a dome: the patched Lost Cities sets one into
 * every dome's glass on the side facing spawn. The council keycard cycles a player through it from
 * the sea; leaving needs no card. Cycling moves the player rather than opening a gap, so the sea
 * never gets in.
 */
public final class DomeAirlock {
    private static final DeferredRegister.Blocks BLOCKS = DeferredRegister.createBlocks(PackPackTweaks.MOD_ID);
    private static final DeferredRegister.Items ITEMS = DeferredRegister.createItems(PackPackTweaks.MOD_ID);

    private static final float BLAST_RESISTANCE = 3_600_000.0f;
    /** How far past the door a player comes out on the dome side: through the glass, into the tube. */
    private static final int INSIDE_STEPS = 3;

    public static final DeferredBlock<DomeGlass> GLASS = BLOCKS.register("dome_glass", () -> new DomeGlass(
            BlockBehaviour.Properties.of()
                    .mapColor(MapColor.COLOR_CYAN)
                    .strength(50.0f, BLAST_RESISTANCE)
                    .requiresCorrectToolForDrops()
                    .sound(SoundType.GLASS)
                    .noOcclusion()
                    .isValidSpawn((state, level, pos, type) -> false)
                    .isRedstoneConductor((state, level, pos) -> false)
                    .isSuffocating((state, level, pos) -> false)
                    .isViewBlocking((state, level, pos) -> false)
                    .noLootTable()));

    public static final DeferredBlock<AirlockDoor> DOOR = BLOCKS.register("dome_airlock", () -> new AirlockDoor(
            BlockBehaviour.Properties.of()
                    .mapColor(MapColor.COLOR_BLACK)
                    .strength(-1.0f, BLAST_RESISTANCE)
                    .sound(SoundType.NETHERITE_BLOCK)
                    .noLootTable()));

    public static final DeferredItem<BlockItem> GLASS_ITEM = ITEMS.registerSimpleBlockItem(GLASS, new Item.Properties());
    public static final DeferredItem<BlockItem> DOOR_ITEM = ITEMS.registerSimpleBlockItem(DOOR, new Item.Properties());

    private DomeAirlock() {
    }

    public static void register(IEventBus modBus) {
        BLOCKS.register(modBus);
        ITEMS.register(modBus);
    }

    public static final class DomeGlass extends TransparentBlock {
        DomeGlass(Properties properties) {
            super(properties);
        }

        @Override
        protected float getDestroyProgress(BlockState state, Player player, BlockGetter level, BlockPos pos) {
            return player.hasCorrectToolForDrops(state) ? super.getDestroyProgress(state, player, level, pos) : 0.0f;
        }
    }

    /** Two of these stacked fill the doorway; FACING points out to sea. */
    public static final class AirlockDoor extends HorizontalDirectionalBlock {
        private static final MapCodec<AirlockDoor> CODEC = simpleCodec(AirlockDoor::new);

        AirlockDoor(Properties properties) {
            super(properties);
            registerDefaultState(stateDefinition.any().setValue(FACING, Direction.WEST));
        }

        @Override
        protected MapCodec<? extends HorizontalDirectionalBlock> codec() {
            return CODEC;
        }

        @Override
        protected void createBlockStateDefinition(StateDefinition.Builder<Block, BlockState> builder) {
            builder.add(FACING);
        }

        @Override
        public BlockState getStateForPlacement(BlockPlaceContext context) {
            return defaultBlockState().setValue(FACING, context.getHorizontalDirection());
        }

        @Override
        protected ItemInteractionResult useItemOn(ItemStack stack, BlockState state, Level level, BlockPos pos, Player player,
                                                  InteractionHand hand, BlockHitResult hit) {
            if (!stack.is(RelicSystems.KEYCARD.get())) {
                return ItemInteractionResult.PASS_TO_DEFAULT_BLOCK_INTERACTION;
            }
            if (!level.isClientSide) {
                cycle(state, level, pos, player, true);
            }
            return ItemInteractionResult.sidedSuccess(level.isClientSide);
        }

        @Override
        protected InteractionResult useWithoutItem(BlockState state, Level level, BlockPos pos, Player player, BlockHitResult hit) {
            if (!level.isClientSide) {
                cycle(state, level, pos, player, false);
            }
            return InteractionResult.sidedSuccess(level.isClientSide);
        }

        private static void cycle(BlockState state, Level level, BlockPos pos, Player player, boolean keycard) {
            Direction out = state.getValue(FACING);
            BlockPos lower = level.getBlockState(pos.below()).is(DOOR.get()) ? pos.below() : pos;
            Vec3 fromDoor = player.position().subtract(Vec3.atCenterOf(lower));
            boolean outside = fromDoor.x * out.getStepX() + fromDoor.z * out.getStepZ() > 0;
            if (outside && !keycard) {
                player.displayClientMessage(Component.translatable("message.packpack_tweaks.airlock.locked"), true);
                return;
            }
            BlockPos to = outside ? lower.relative(out.getOpposite(), INSIDE_STEPS) : lower.relative(out);
            player.teleportTo(to.getX() + 0.5, to.getY(), to.getZ() + 0.5);
            level.playSound(null, lower, SoundEvents.IRON_DOOR_OPEN, SoundSource.BLOCKS, 1.0f, 0.8f);
            player.displayClientMessage(Component.translatable(
                    "message.packpack_tweaks.airlock." + (outside ? "enter" : "leave")), true);
        }
    }
}
