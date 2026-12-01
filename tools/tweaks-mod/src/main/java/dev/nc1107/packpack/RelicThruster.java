package dev.nc1107.packpack;

import com.simibubi.create.content.kinetics.base.DirectionalKineticBlock;
import com.simibubi.create.content.kinetics.base.GeneratingKineticBlockEntity;
import com.simibubi.create.foundation.block.IBE;
import net.minecraft.core.BlockPos;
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
 * turns a shaft (a Create rotation source) while it gets a redstone signal, so wired to the relic
 * battery it runs around noon until the battery is repaired and then day and night. It drives the
 * submarine propellers the player crafts from dredge iron; on the saucer a 3x3 of them at 64 RPM
 * cruises at about 3 blocks a second. It is a full block, so the shaft it drives shows the turning
 * and its ring lights up while it runs.
 */
public final class RelicThruster {
    private static final DeferredRegister.Blocks BLOCKS = DeferredRegister.createBlocks(PackPackTweaks.MOD_ID);
    private static final DeferredRegister.Items ITEMS = DeferredRegister.createItems(PackPackTweaks.MOD_ID);
    private static final DeferredRegister<BlockEntityType<?>> BLOCK_ENTITIES =
            DeferredRegister.create(Registries.BLOCK_ENTITY_TYPE, PackPackTweaks.MOD_ID);

    static final int SPEED = 64;
    /** Stress units per RPM: a 3x3 of propellers is about 324 on its own, and a pump and a gearshift share the shaft. */
    static final float CAPACITY = 512.0f;

    public static final DeferredBlock<ThrusterBlock> BLOCK = BLOCKS.register("relic_thruster", () -> new ThrusterBlock(
            BlockBehaviour.Properties.of()
                    .mapColor(MapColor.COLOR_BLACK)
                    .strength(5.0f, 1200.0f)
                    .requiresCorrectToolForDrops()
                    .sound(SoundType.NETHERITE_BLOCK)));

    public static final DeferredItem<BlockItem> ITEM = ITEMS.registerSimpleBlockItem(BLOCK, new Item.Properties().stacksTo(1));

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
            boolean powered = level.hasNeighborSignal(pos);
            if (level.isClientSide || powered == state.getValue(POWERED)) {
                return;
            }
            level.setBlock(pos, state.setValue(POWERED, powered), Block.UPDATE_CLIENTS);
            withBlockEntityDo(level, pos, GeneratingKineticBlockEntity::updateGeneratedRotation);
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
        public ThrusterBlockEntity(BlockPos pos, BlockState state) {
            super(BLOCK_ENTITY.get(), pos, state);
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
