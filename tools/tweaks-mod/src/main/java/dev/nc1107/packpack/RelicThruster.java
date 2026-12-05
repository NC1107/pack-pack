package dev.nc1107.packpack;

import com.simibubi.create.content.kinetics.base.DirectionalKineticBlock;
import com.simibubi.create.content.kinetics.base.GeneratingKineticBlockEntity;
import com.simibubi.create.foundation.block.IBE;
import java.util.List;
import net.minecraft.ChatFormatting;
import net.minecraft.core.BlockPos;
import net.minecraft.network.chat.Component;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.TooltipFlag;
import net.minecraft.core.Direction;
import net.minecraft.core.Direction.Axis;
import net.minecraft.core.registries.Registries;
import net.minecraft.world.item.BlockItem;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.context.BlockPlaceContext;
import net.minecraft.world.level.Level;
import net.minecraft.world.level.LevelReader;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.SoundType;
import net.minecraft.world.level.block.entity.BlockEntityType;
import net.minecraft.world.level.block.state.BlockBehaviour;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.block.state.StateDefinition;
import net.minecraft.world.level.block.state.properties.BlockStateProperties;
import net.minecraft.world.level.block.state.properties.BooleanProperty;
import net.minecraft.world.level.material.MapColor;
import net.neoforged.bus.api.IEventBus;
import net.neoforged.neoforge.registries.DeferredBlock;
import net.neoforged.neoforge.registries.DeferredHolder;
import net.neoforged.neoforge.registries.DeferredItem;
import net.neoforged.neoforge.registries.DeferredRegister;

/**
 * The relic thruster from the wreck near spawn: the drive that gets the start sub moving again. It
 * turns a shaft (a Create rotation source) while it gets a redstone signal or while a repaired,
 * powered relic battery is within reach, so in the sub the battery runs it day and night and a
 * lever still runs it for the dredge. It drives the submarine propellers the player crafts from
 * dredge iron; a 3x3 of them at 48 RPM cruises at about 4 blocks a second. It is a full block, so
 * the shaft it drives shows the turning and its ring lights up while it runs.
 */
public final class RelicThruster {
    private static final DeferredRegister.Blocks BLOCKS = DeferredRegister.createBlocks(PackPackTweaks.MOD_ID);
    private static final DeferredRegister.Items ITEMS = DeferredRegister.createItems(PackPackTweaks.MOD_ID);
    private static final DeferredRegister<BlockEntityType<?>> BLOCK_ENTITIES =
            DeferredRegister.create(Registries.BLOCK_ENTITY_TYPE, PackPackTweaks.MOD_ID);

    /** 48 RPM drives the 3x3 screw at about 4 blocks a second near the floor, the cruise the voyage is paced for. */
    static final int SPEED = 48;
    static final int BATTERY_REACH = ThrusterRule.BATTERY_REACH;
    /** The battery does not tell its neighbours when it comes on or goes flat, so the thruster asks the registry. */
    static final int BATTERY_CHECK_TICKS = 20;
    /** Stress units per RPM: a 3x3 of propellers is about 324 on its own, and a pump and a gearshift share the shaft. */
    static final float CAPACITY = 512.0f;

    public static final DeferredBlock<ThrusterBlock> BLOCK = BLOCKS.register("relic_thruster", () -> new ThrusterBlock(
            BlockBehaviour.Properties.of()
                    .mapColor(MapColor.COLOR_BLACK)
                    .strength(5.0f, 1200.0f)
                    .sound(SoundType.NETHERITE_BLOCK)));

    public static final DeferredItem<BlockItem> ITEM = ITEMS.register("relic_thruster",
            () -> new ThrusterItem(BLOCK.get(), new Item.Properties().stacksTo(1)));

    /** The thruster's item carries the guidance for it: where it goes and when it turns. */
    static final class ThrusterItem extends BlockItem {
        ThrusterItem(Block block, Properties properties) {
            super(block, properties);
        }

        @Override
        public void appendHoverText(ItemStack stack, TooltipContext context, List<Component> lines, TooltipFlag flag) {
            for (String key : DriveTooltip.THRUSTER_LINES) {
                lines.add(Component.translatable(key).withStyle(ChatFormatting.GRAY));
            }
        }
    }

    @SuppressWarnings("DataFlowIssue")
    public static final DeferredHolder<BlockEntityType<?>, BlockEntityType<ThrusterBlockEntity>> BLOCK_ENTITY =
            BLOCK_ENTITIES.register("relic_thruster", () -> BlockEntityType.Builder.of(ThrusterBlockEntity::new, BLOCK.get()).build(null));

    private RelicThruster() {
    }

    public static void register(IEventBus modBus) {
        BLOCKS.register(modBus);
        ITEMS.register(modBus);
        BLOCK_ENTITIES.register(modBus);
    }

    public static final class ThrusterBlock extends DirectionalKineticBlock implements IBE<ThrusterBlockEntity> {
        public static final BooleanProperty POWERED = BlockStateProperties.POWERED;

        ThrusterBlock(Properties properties) {
            super(properties);
            registerDefaultState(defaultBlockState().setValue(POWERED, false));
        }

        @Override
        protected void createBlockStateDefinition(StateDefinition.Builder<Block, BlockState> builder) {
            super.createBlockStateDefinition(builder.add(POWERED));
        }

        /** Seats itself: its shaft faces the neighbour that offers a shaft back, the gearbox in its cradle. */
        @Override
        public BlockState getStateForPlacement(BlockPlaceContext context) {
            Direction preferred = getPreferredFacing(context);
            boolean sneaking = context.getPlayer() != null && context.getPlayer().isShiftKeyDown();
            BlockState state = preferred != null && !sneaking
                    ? defaultBlockState().setValue(FACING, preferred)
                    : super.getStateForPlacement(context);
            return state == null ? null : state.setValue(POWERED, context.getLevel().hasNeighborSignal(context.getClickedPos()));
        }

        @Override
        protected void neighborChanged(BlockState state, Level level, BlockPos pos, Block block, BlockPos from, boolean moving) {
            super.neighborChanged(state, level, pos, block, from, moving);
            if (level.isClientSide) {
                return;
            }
            withBlockEntityDo(level, pos, ThrusterBlockEntity::refreshRunning);
        }

        @Override
        public boolean hasShaftTowards(LevelReader level, BlockPos pos, BlockState state, Direction face) {
            return face == state.getValue(FACING);
        }

        @Override
        public Axis getRotationAxis(BlockState state) {
            return state.getValue(FACING).getAxis();
        }

        @Override
        public Class<ThrusterBlockEntity> getBlockEntityClass() {
            return ThrusterBlockEntity.class;
        }

        @Override
        public BlockEntityType<? extends ThrusterBlockEntity> getBlockEntityType() {
            return BLOCK_ENTITY.get();
        }
    }

    public static final class ThrusterBlockEntity extends GeneratingKineticBlockEntity {
        private boolean batteryRuns;
        private boolean reconciled;
        private int sinceCheck = BATTERY_CHECK_TICKS;

        public ThrusterBlockEntity(BlockPos pos, BlockState state) {
            super(BLOCK_ENTITY.get(), pos, state);
        }

        @Override
        public void tick() {
            super.tick();
            if (level == null || level.isClientSide || ++sinceCheck < BATTERY_CHECK_TICKS) {
                return;
            }
            sinceCheck = 0;
            boolean before = batteryRuns;
            batteryRuns = batteryInReach();
            // The first check also settles a thruster that was saved running with nothing left to run it.
            if (ThrusterRule.needsRefresh(reconciled, before, batteryRuns)) {
                refreshRunning();
            }
            reconciled = true;
        }

        /** The thruster's block state and rotation follow the redstone signal and the battery. */
        void refreshRunning() {
            BlockState state = getBlockState();
            if (level == null || !state.is(BLOCK.get())) {
                return;
            }
            boolean running = ThrusterRule.runs(level.hasNeighborSignal(worldPosition), batteryRuns);
            if (running != state.getValue(ThrusterBlock.POWERED)) {
                level.setBlock(worldPosition, state.setValue(ThrusterBlock.POWERED, running), Block.UPDATE_CLIENTS);
                updateGeneratedRotation();
            }
        }

        private boolean batteryInReach() {
            BatteryRegistry registry = BatteryTracking.of(level);
            for (BlockPos p : registry.within(worldPosition, BATTERY_REACH)) {
                BlockState s = level.getBlockState(p);
                if (!s.is(RelicSystems.BATTERY.get())) {
                    registry.remove(p);
                } else if (ThrusterRule.batteryPowers(s.getValue(RelicSystems.RelicBattery.REPAIRED),
                        s.getValue(RelicSystems.RelicBattery.POWERED), p.distSqr(worldPosition))) {
                    return true;
                }
            }
            return false;
        }

        @Override
        public void initialize() {
            super.initialize();
            if (!hasSource() || getGeneratedSpeed() > getTheoreticalSpeed()) {
                updateGeneratedRotation();
            }
        }

        @Override
        public float getGeneratedSpeed() {
            BlockState state = getBlockState();
            if (!state.is(BLOCK.get()) || !state.getValue(ThrusterBlock.POWERED)) {
                return 0;
            }
            return convertToDirection(SPEED, state.getValue(ThrusterBlock.FACING));
        }

        @Override
        public float calculateAddedStressCapacity() {
            lastCapacityProvided = CAPACITY;
            return CAPACITY;
        }
    }
}
