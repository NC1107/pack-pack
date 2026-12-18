package dev.nc1107.packpack;

import mcjty.lostcities.api.ILostSphere;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.sounds.SoundEvents;
import net.minecraft.world.InteractionResult;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.item.BlockItem;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.context.BlockPlaceContext;
import net.minecraft.world.level.ChunkPos;
import net.minecraft.world.level.Level;
import net.minecraft.world.level.block.Blocks;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.HorizontalDirectionalBlock;
import net.minecraft.world.level.block.SoundType;
import net.minecraft.world.level.block.state.BlockBehaviour;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.block.state.StateDefinition;
import net.minecraft.world.level.chunk.ChunkAccess;
import net.minecraft.world.level.material.MapColor;
import net.minecraft.world.phys.BlockHitResult;
import net.neoforged.bus.api.IEventBus;
import net.neoforged.bus.api.SubscribeEvent;
import net.neoforged.fml.common.EventBusSubscriber;
import net.neoforged.neoforge.event.level.ChunkEvent;
import net.neoforged.neoforge.registries.DeferredBlock;
import net.neoforged.neoforge.registries.DeferredItem;
import net.neoforged.neoforge.registries.DeferredRegister;

import com.mojang.serialization.MapCodec;

/**
 * The Council's requisition terminal: set into the landing's wall of every dome's airlock pier over the cache barrel,
 * it is the reason to come back to a dome. A player uses it to see the day's requests and the wares coins buy
 * ({@link CouncilTrader}); what each terminal has paid and sold is kept per terminal ({@link CouncilBoard}).
 * Like the airlock door it is the Council's, so it is never broken or carried to a place with a fresh board.
 */
@EventBusSubscriber(modid = PackPackTweaks.MOD_ID)
public final class CouncilTerminal {
    private static final DeferredRegister.Blocks BLOCKS = DeferredRegister.createBlocks(PackPackTweaks.MOD_ID);
    private static final float BLAST_RESISTANCE = 3_600_000.0f;

    public static final DeferredBlock<Terminal> BLOCK = BLOCKS.register("council_terminal", () -> new Terminal(
            BlockBehaviour.Properties.of()
                    .mapColor(MapColor.COLOR_CYAN)
                    .strength(-1.0f, BLAST_RESISTANCE)
                    .sound(SoundType.NETHERITE_BLOCK)
                    .lightLevel(state -> 8)
                    .noLootTable()));

    public static final DeferredItem<BlockItem> ITEM = PackPackItems.ITEMS.registerSimpleBlockItem(BLOCK, new Item.Properties());

    private CouncilTerminal() {
    }

    public static void register(IEventBus modBus) {
        BLOCKS.register(modBus);
    }

    public static final class Terminal extends HorizontalDirectionalBlock {
        private static final MapCodec<Terminal> CODEC = simpleCodec(Terminal::new);

        Terminal(Properties properties) {
            super(properties);
            registerDefaultState(stateDefinition.any().setValue(FACING, Direction.NORTH));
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
            return defaultBlockState().setValue(FACING, context.getHorizontalDirection().getOpposite());
        }

        @Override
        protected InteractionResult useWithoutItem(BlockState state, Level level, BlockPos pos, Player player, BlockHitResult hit) {
            if (level instanceof ServerLevel server) {
                server.playSound(null, pos, SoundEvents.UI_LOOM_SELECT_PATTERN, net.minecraft.sounds.SoundSource.BLOCKS, 1.0f, 1.0f);
                CouncilTrader.open(player, server, pos);
            }
            return InteractionResult.sidedSuccess(level.isClientSide);
        }
    }

    /**
     * Sets the terminal into the chunk that holds a dome's cache barrel, new or old: a dome made before the terminal
     * existed gets one the first time its airlock loads. Only the glass the generator lined the pier with is replaced,
     * and only over a barrel.
     */
    @SubscribeEvent
    public static void onChunkLoad(ChunkEvent.Load event) {
        if (!(event.getLevel() instanceof ServerLevel level) || level.dimension() != Level.OVERWORLD) {
            return;
        }
        ChunkAccess chunk = event.getChunk();
        ILostSphere sphere = DomeClearance.sphereOfCell(level, chunk.getPos());
        if (sphere == null || !sphere.isEnabled() || sphere.getCenterPos() == null || sphere.getAirlockDoor() == null) {
            return;
        }
        seat(chunk, CouncilSite.of(sphere.getCenterPos(), sphere.getAirlockDoor()));
    }

    static void seat(ChunkAccess chunk, CouncilSite.Spot spot) {
        if (!new ChunkPos(spot.pos()).equals(chunk.getPos())) {
            return;
        }
        BlockState over = chunk.getBlockState(spot.pos());
        if (chunk.getBlockState(spot.barrel()).is(Blocks.BARREL) && over.is(DomeAirlock.GLASS.get())) {
            chunk.setBlockState(spot.pos(), BLOCK.get().defaultBlockState().setValue(HorizontalDirectionalBlock.FACING, spot.facing()), false);
        }
    }
}
