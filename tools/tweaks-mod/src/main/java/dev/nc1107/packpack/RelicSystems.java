package dev.nc1107.packpack;

import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.network.chat.Component;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.util.RandomSource;
import net.minecraft.world.InteractionHand;
import net.minecraft.world.InteractionResult;
import net.minecraft.world.ItemInteractionResult;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.level.BlockGetter;
import net.minecraft.world.level.Level;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.SoundType;
import net.minecraft.world.level.block.state.BlockBehaviour;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.block.state.StateDefinition;
import net.minecraft.world.level.block.state.properties.BlockStateProperties;
import net.minecraft.world.level.block.state.properties.BooleanProperty;
import net.minecraft.world.level.material.MapColor;
import net.minecraft.world.phys.BlockHitResult;
import net.neoforged.bus.api.IEventBus;
import net.neoforged.neoforge.registries.DeferredBlock;
import net.neoforged.neoforge.registries.DeferredItem;
import net.neoforged.neoforge.registries.DeferredRegister;

import javax.annotation.Nullable;

/**
 * The start sub's own systems. The relic battery is flat: it only gives power around noon, when
 * a little light reaches the sea floor, until it is repaired with a power cell made from what the
 * dredge brings up. The relic computer decrypts the council records, which prints the keycard that
 * opens the domes' airlocks, but decrypting needs steady power: the noon charge alone won't hold,
 * so the keycard waits for the repaired battery. Walking to the first dome only takes a few
 * minutes, so this is what makes the dredge and the repair the way into chapter 1's ending.
 */
public final class RelicSystems {
    private static final DeferredRegister.Blocks BLOCKS = DeferredRegister.createBlocks(PackPackTweaks.MOD_ID);
    private static final DeferredRegister.Items ITEMS = DeferredRegister.createItems(PackPackTweaks.MOD_ID);

    /** Around noon, 10:00 to 14:00 in game time: the only light that reaches the floor. */
    private static final long NOON_START = 4000;
    private static final long NOON_END = 8000;
    private static final int CHECK_TICKS = 100;
    /** How far the computer looks for the battery. */
    private static final int BATTERY_REACH = 8;
    static final String PRINTED_KEYCARD = "packpack_keycard_printed";

    private static final BlockBehaviour.Properties RELIC = BlockBehaviour.Properties.of()
            .mapColor(MapColor.COLOR_BLACK).strength(50.0f, 1200.0f).sound(SoundType.NETHERITE_BLOCK).noLootTable();

    public static final DeferredBlock<RelicBattery> BATTERY = BLOCKS.register("relic_battery", () -> new RelicBattery(RELIC));
    public static final DeferredBlock<RelicComputer> COMPUTER = BLOCKS.register("relic_computer", () -> new RelicComputer(RELIC));
    public static final DeferredItem<Item> POWER_CELL = ITEMS.registerSimpleItem("relic_power_cell", new Item.Properties().stacksTo(16));
    public static final DeferredItem<Item> KEYCARD = ITEMS.registerSimpleItem("council_keycard", new Item.Properties().stacksTo(1));

    static {
        ITEMS.registerSimpleBlockItem(BATTERY);
        ITEMS.registerSimpleBlockItem(COMPUTER);
    }

    private RelicSystems() {
    }

    public static void register(IEventBus modBus) {
        BLOCKS.register(modBus);
        ITEMS.register(modBus);
    }

    static boolean isNoon(Level level) {
        long time = level.getDayTime() % 24000;
        return time >= NOON_START && time < NOON_END;
    }

    public static final class RelicBattery extends Block {
        public static final BooleanProperty POWERED = BlockStateProperties.POWERED;
        public static final BooleanProperty REPAIRED = BooleanProperty.create("repaired");

        RelicBattery(Properties properties) {
            super(properties);
            registerDefaultState(stateDefinition.any().setValue(POWERED, false).setValue(REPAIRED, false));
        }

        @Override
        protected void createBlockStateDefinition(StateDefinition.Builder<Block, BlockState> builder) {
            builder.add(POWERED, REPAIRED);
        }

        @Override
        protected void onPlace(BlockState state, Level level, BlockPos pos, BlockState old, boolean moved) {
            level.scheduleTick(pos, this, 1);
        }

        @Override
        protected void tick(BlockState state, ServerLevel level, BlockPos pos, RandomSource random) {
            boolean powered = state.getValue(REPAIRED) || isNoon(level);
            if (powered != state.getValue(POWERED)) {
                level.setBlockAndUpdate(pos, state.setValue(POWERED, powered));
            }
            level.scheduleTick(pos, this, CHECK_TICKS);
        }

        @Override
        protected boolean isSignalSource(BlockState state) {
            return true;
        }

        @Override
        protected int getSignal(BlockState state, BlockGetter level, BlockPos pos, Direction direction) {
            return state.getValue(POWERED) ? 15 : 0;
        }

        @Override
        protected ItemInteractionResult useItemOn(ItemStack stack, BlockState state, Level level, BlockPos pos, Player player,
                                                  InteractionHand hand, BlockHitResult hit) {
            if (!stack.is(POWER_CELL.get()) || state.getValue(REPAIRED)) {
                return ItemInteractionResult.PASS_TO_DEFAULT_BLOCK_INTERACTION;
            }
            if (!level.isClientSide) {
                stack.consume(1, player);
                level.setBlockAndUpdate(pos, state.setValue(REPAIRED, true).setValue(POWERED, true));
                player.displayClientMessage(Component.translatable("message.packpack_tweaks.battery.repaired"), false);
            }
            return ItemInteractionResult.sidedSuccess(level.isClientSide);
        }

        @Override
        protected InteractionResult useWithoutItem(BlockState state, Level level, BlockPos pos, Player player, BlockHitResult hit) {
            if (!level.isClientSide) {
                String key = state.getValue(REPAIRED) ? "repaired" : state.getValue(POWERED) ? "noon" : "flat";
                player.displayClientMessage(Component.translatable("message.packpack_tweaks.battery." + key), true);
            }
            return InteractionResult.sidedSuccess(level.isClientSide);
        }
    }

    public static final class RelicComputer extends Block {
        RelicComputer(Properties properties) {
            super(properties);
        }

        @Override
        protected InteractionResult useWithoutItem(BlockState state, Level level, BlockPos pos, Player player, BlockHitResult hit) {
            if (level.isClientSide) {
                return InteractionResult.SUCCESS;
            }
            BlockState battery = batteryNear(level, pos);
            if (battery == null || !battery.getValue(RelicBattery.POWERED)) {
                player.displayClientMessage(Component.translatable("message.packpack_tweaks.computer.dark"), true);
            } else if (!battery.getValue(RelicBattery.REPAIRED)) {
                player.displayClientMessage(Component.translatable("message.packpack_tweaks.computer.flicker"), false);
            } else if (player.getTags().contains(PRINTED_KEYCARD)) {
                player.displayClientMessage(Component.translatable("message.packpack_tweaks.computer.done"), true);
            } else {
                player.addTag(PRINTED_KEYCARD);
                player.getInventory().placeItemBackInInventory(new ItemStack(KEYCARD.get()));
                player.displayClientMessage(Component.translatable("message.packpack_tweaks.computer.keycard"), false);
            }
            return InteractionResult.CONSUME;
        }

        /** The best battery in reach: a repaired one over a powered one over a flat one. */
        @Nullable
        private static BlockState batteryNear(Level level, BlockPos pos) {
            BlockState best = null;
            for (BlockPos p : BlockPos.betweenClosed(pos.offset(-BATTERY_REACH, -BATTERY_REACH, -BATTERY_REACH),
                    pos.offset(BATTERY_REACH, BATTERY_REACH, BATTERY_REACH))) {
                BlockState s = level.getBlockState(p);
                if (s.is(BATTERY.get()) && (best == null || rank(s) > rank(best))) {
                    best = s;
                }
            }
            return best;
        }

        private static int rank(BlockState battery) {
            return (battery.getValue(RelicBattery.REPAIRED) ? 2 : 0) + (battery.getValue(RelicBattery.POWERED) ? 1 : 0);
        }
    }
}
