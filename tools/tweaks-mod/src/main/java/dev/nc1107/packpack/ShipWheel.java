package dev.nc1107.packpack;

import com.mojang.serialization.MapCodec;
import dev.ryanhcode.sable.Sable;
import io.netty.buffer.ByteBuf;
import java.util.List;
import net.minecraft.ChatFormatting;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.core.registries.Registries;
import net.minecraft.network.chat.Component;
import net.minecraft.network.codec.ByteBufCodecs;
import net.minecraft.network.codec.StreamCodec;
import net.minecraft.network.protocol.common.custom.CustomPacketPayload;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.InteractionResult;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.item.BlockItem;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.TooltipFlag;
import net.minecraft.world.item.context.BlockPlaceContext;
import net.minecraft.world.level.BlockGetter;
import net.minecraft.world.level.Level;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.EntityBlock;
import net.minecraft.world.level.block.HorizontalDirectionalBlock;
import net.minecraft.world.level.block.SoundType;
import net.minecraft.world.level.block.entity.BlockEntity;
import net.minecraft.world.level.block.entity.BlockEntityTicker;
import net.minecraft.world.level.block.entity.BlockEntityType;
import net.minecraft.world.level.block.state.BlockBehaviour;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.block.state.StateDefinition;
import net.minecraft.world.level.material.MapColor;
import net.minecraft.world.phys.BlockHitResult;
import net.minecraft.world.phys.Vec3;
import net.minecraft.world.phys.shapes.CollisionContext;
import net.minecraft.world.phys.shapes.VoxelShape;
import net.neoforged.bus.api.IEventBus;
import net.neoforged.bus.api.SubscribeEvent;
import net.neoforged.fml.common.EventBusSubscriber;
import net.neoforged.neoforge.event.entity.player.PlayerEvent;
import net.neoforged.neoforge.network.PacketDistributor;
import net.neoforged.neoforge.network.event.RegisterPayloadHandlersEvent;
import net.neoforged.neoforge.network.handling.IPayloadContext;
import net.neoforged.neoforge.registries.DeferredBlock;
import net.neoforged.neoforge.registries.DeferredHolder;
import net.neoforged.neoforge.registries.DeferredItem;
import net.neoforged.neoforge.registries.DeferredRegister;

/**
 * The start sub's ship's wheel, which a captain takes with a right-click to drive her. It stands in front of the pilot's
 * seat and sends the helm's own movement orders (the links the typewriter used to send), so the helm cannot tell which
 * of them gave the order. While the player holds the wheel the client reads W, S, A, D, space and shift and tells the
 * server which are down; Esc, a screen or walking off lets go.
 */
@EventBusSubscriber(modid = PackPackTweaks.MOD_ID)
public final class ShipWheel {
    private static final DeferredRegister.Blocks BLOCKS = DeferredRegister.createBlocks(PackPackTweaks.MOD_ID);
    private static final DeferredRegister<BlockEntityType<?>> BLOCK_ENTITIES =
            DeferredRegister.create(Registries.BLOCK_ENTITY_TYPE, PackPackTweaks.MOD_ID);

    /** How far from the wheel a captain may stand and still hold it. */
    static final double HOLD_RANGE = 6.0;

    public static final DeferredBlock<WheelBlock> BLOCK = BLOCKS.register("ship_wheel", () -> new WheelBlock(
            BlockBehaviour.Properties.of()
                    .mapColor(MapColor.COLOR_BLACK)
                    .strength(50.0f, 1200.0f)
                    .noOcclusion()
                    .sound(SoundType.NETHERITE_BLOCK)));

    public static final DeferredItem<BlockItem> ITEM = PackPackItems.ITEMS.register("ship_wheel", () -> new WheelItem(BLOCK.get(), new Item.Properties()));

    /** The wheel's item says how it is used, since nothing on the block does. */
    static final class WheelItem extends BlockItem {
        WheelItem(Block block, Properties properties) {
            super(block, properties);
        }

        @Override
        public void appendHoverText(ItemStack stack, TooltipContext context, List<Component> lines, TooltipFlag flag) {
            for (String key : DriveTooltip.WHEEL_LINES) {
                lines.add(Component.translatable(key).withStyle(ChatFormatting.GRAY));
            }
        }
    }

    @SuppressWarnings("DataFlowIssue")
    public static final DeferredHolder<BlockEntityType<?>, BlockEntityType<ShipWheelBlockEntity>> BLOCK_ENTITY =
            BLOCK_ENTITIES.register("ship_wheel", () -> BlockEntityType.Builder.of(ShipWheelBlockEntity::new, BLOCK.get()).build(null));

    private ShipWheel() {
    }

    public static void register(IEventBus modBus) {
        BLOCKS.register(modBus);
        BLOCK_ENTITIES.register(modBus);
        modBus.addListener(ShipWheel::registerPayloads);
    }

    public static final class WheelBlock extends HorizontalDirectionalBlock implements EntityBlock {
        private static final MapCodec<WheelBlock> CODEC = simpleCodec(WheelBlock::new);
        /** The pedestal's housing and the wheel standing in front of it, which is a little less than the block. */
        private static final VoxelShape SHAPE = Block.box(2, 0, 1, 14, 15, 15);

        WheelBlock(Properties properties) {
            super(properties);
            registerDefaultState(stateDefinition.any().setValue(FACING, Direction.SOUTH));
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
        protected VoxelShape getShape(BlockState state, BlockGetter level,
                                                                       BlockPos pos, CollisionContext context) {
            return SHAPE;
        }

        /** The wheel faces the player who places it, as a helm does. */
        @Override
        public BlockState getStateForPlacement(BlockPlaceContext context) {
            return defaultBlockState().setValue(FACING, context.getHorizontalDirection().getOpposite());
        }

        @Override
        public BlockEntity newBlockEntity(BlockPos pos, BlockState state) {
            return new ShipWheelBlockEntity(pos, state);
        }

        @Override
        public <T extends BlockEntity> BlockEntityTicker<T> getTicker(Level level, BlockState state, BlockEntityType<T> type) {
            if (level.isClientSide || type != BLOCK_ENTITY.get()) {
                return null;
            }
            return (l, p, s, be) -> ((ShipWheelBlockEntity) be).serverTick((ServerLevel) l);
        }

        @Override
        protected InteractionResult useWithoutItem(BlockState state, Level level, BlockPos pos, Player player, BlockHitResult hit) {
            if (level instanceof ServerLevel server && player instanceof ServerPlayer captain
                    && server.getBlockEntity(pos) instanceof ShipWheelBlockEntity wheel) {
                wheel.take(captain);
            }
            return InteractionResult.sidedSuccess(level.isClientSide);
        }
    }

    /** The wheel's world position, whether it is in the world or in a ship's plot. */
    static Vec3 worldCentre(Level level, BlockPos pos) {
        return Sable.HELPER.projectOutOfSubLevel(level, Vec3.atCenterOf(pos));
    }

    // ---- the wire -----------------------------------------------------------------------------------------

    /** Server to client: the player has taken the wheel at this position, or has lost it. */
    public record Control(BlockPos pos, boolean on) implements CustomPacketPayload {
        static final Type<Control> TYPE = new Type<>(ResourceLocation.fromNamespaceAndPath(PackPackTweaks.MOD_ID, "wheel_control"));
        static final StreamCodec<ByteBuf, Control> CODEC = StreamCodec.composite(
                BlockPos.STREAM_CODEC, Control::pos, ByteBufCodecs.BOOL, Control::on, Control::new);

        @Override
        public Type<? extends CustomPacketPayload> type() {
            return TYPE;
        }
    }

    /** Client to server: which of the wheel's keys are down (a WheelKeys mask), or WheelKeys.RELEASE. */
    public record Keys(BlockPos pos, int mask) implements CustomPacketPayload {
        static final Type<Keys> TYPE = new Type<>(ResourceLocation.fromNamespaceAndPath(PackPackTweaks.MOD_ID, "wheel_keys"));
        static final StreamCodec<ByteBuf, Keys> CODEC = StreamCodec.composite(
                BlockPos.STREAM_CODEC, Keys::pos, ByteBufCodecs.VAR_INT, Keys::mask, Keys::new);

        @Override
        public Type<? extends CustomPacketPayload> type() {
            return TYPE;
        }
    }

    private static void registerPayloads(RegisterPayloadHandlersEvent event) {
        event.registrar("1")
                .playToClient(Control.TYPE, Control.CODEC, ShipWheel::receiveControl)
                .playToServer(Keys.TYPE, Keys.CODEC, ShipWheel::receiveKeys);
    }

    private static void receiveControl(Control control, IPayloadContext context) {
        context.enqueueWork(() -> ShipWheelClient.control(control.pos(), control.on()));
    }

    private static void receiveKeys(Keys keys, IPayloadContext context) {
        context.enqueueWork(() -> {
            if (!(context.player() instanceof ServerPlayer player) || !(player.level().getBlockEntity(keys.pos()) instanceof ShipWheelBlockEntity wheel)) {
                return;
            }
            wheel.hear(player, keys.mask());
        });
    }

    static void tell(ServerPlayer player, BlockPos pos, boolean on) {
        PacketDistributor.sendToPlayer(player, new Control(pos, on));
    }

    static Component message(String key) {
        return Component.translatable("message.packpack_tweaks.wheel." + key);
    }

    @SubscribeEvent
    public static void onLogout(PlayerEvent.PlayerLoggedOutEvent event) {
        if (event.getEntity() instanceof ServerPlayer player) {
            ShipWheelBlockEntity.letGo(player);
        }
    }
}
