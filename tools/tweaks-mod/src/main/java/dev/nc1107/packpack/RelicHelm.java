package dev.nc1107.packpack;

import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.network.chat.Component;
import net.minecraft.server.MinecraftServer;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.sounds.SoundEvents;
import net.minecraft.sounds.SoundSource;
import net.minecraft.world.InteractionResult;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.item.BlockItem;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.context.BlockPlaceContext;
import net.minecraft.world.level.Level;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.HorizontalDirectionalBlock;
import net.minecraft.world.level.block.SoundType;
import net.minecraft.world.level.block.state.BlockBehaviour;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.block.state.StateDefinition;
import net.minecraft.world.level.block.state.properties.BooleanProperty;
import net.minecraft.world.level.material.Fluids;
import net.minecraft.world.level.material.MapColor;
import net.minecraft.world.phys.BlockHitResult;
import net.neoforged.bus.api.IEventBus;
import net.neoforged.neoforge.registries.DeferredBlock;
import net.neoforged.neoforge.registries.DeferredItem;
import net.neoforged.neoforge.registries.DeferredRegister;

import com.mojang.serialization.MapCodec;

/**
 * The start sub's helm, the chapter 1 launch. Once the relic battery is repaired, a relic thruster is
 * aboard and the cabin is dry, it frees the saucer from the bottom: everything in its footprint
 * becomes one Sable ship, which the thruster can drive. The saucer is built centred on the world
 * spawn, so its footprint is a fixed box around the spawn (tests/test_worldgen.py keeps it in step
 * with tools/start_sub.py). The escape pod stays behind, outside that box, as the respawn until a
 * dome is reached.
 */
public final class RelicHelm {
    private static final DeferredRegister.Blocks BLOCKS = DeferredRegister.createBlocks(PackPackTweaks.MOD_ID);
    private static final DeferredRegister.Items ITEMS = DeferredRegister.createItems(PackPackTweaks.MOD_ID);

    /** The saucer's footprint around the world spawn, which stands on its deck. It reaches out to
     *  the airlock on the south side and stops short of the escape pod on the west. */
    static final int REACH = 14;
    static final int WEST_REACH = 13;
    static final int BELOW_SPAWN = 2;
    static final int ABOVE_SPAWN = 8;
    /** The cabin the hull check looks for water in: within this radius, spawn height and up. */
    static final int CABIN_RADIUS = 9;
    static final int CABIN_HEIGHT = 5;
    /** Players this close to the spawn when she launches are aboard. */
    private static final double CREW_REACH = 24.0;
    /** Plants that would otherwise come along as loose bits of ship. */
    private static final String[] SEA_PLANTS = {"minecraft:kelp", "minecraft:kelp_plant", "minecraft:seagrass", "minecraft:tall_seagrass"};

    public static final BooleanProperty LAUNCHED = BooleanProperty.create("launched");

    public static final DeferredBlock<HelmBlock> BLOCK = BLOCKS.register("relic_helm", () -> new HelmBlock(
            BlockBehaviour.Properties.of()
                    .mapColor(MapColor.COLOR_BLACK)
                    .strength(50.0f, 1200.0f)
                    .sound(SoundType.NETHERITE_BLOCK)
                    .noLootTable()));

    public static final DeferredItem<BlockItem> ITEM = ITEMS.registerSimpleBlockItem(BLOCK, new Item.Properties());

    private RelicHelm() {
    }

    public static void register(IEventBus modBus) {
        BLOCKS.register(modBus);
        ITEMS.register(modBus);
    }

    public static final class HelmBlock extends HorizontalDirectionalBlock {
        private static final MapCodec<HelmBlock> CODEC = simpleCodec(HelmBlock::new);

        HelmBlock(Properties properties) {
            super(properties);
            registerDefaultState(stateDefinition.any().setValue(FACING, Direction.SOUTH).setValue(LAUNCHED, false));
        }

        @Override
        protected MapCodec<? extends HorizontalDirectionalBlock> codec() {
            return CODEC;
        }

        @Override
        protected void createBlockStateDefinition(StateDefinition.Builder<Block, BlockState> builder) {
            builder.add(FACING, LAUNCHED);
        }

        @Override
        public BlockState getStateForPlacement(BlockPlaceContext context) {
            return defaultBlockState().setValue(FACING, context.getHorizontalDirection().getOpposite());
        }

        @Override
        protected InteractionResult useWithoutItem(BlockState state, Level level, BlockPos pos, Player player, BlockHitResult hit) {
            if (level instanceof ServerLevel server) {
                String result = launch(state, server, pos);
                player.displayClientMessage(Component.translatable("message.packpack_tweaks.helm." + result), false);
            }
            return InteractionResult.sidedSuccess(level.isClientSide);
        }
    }

    /** Runs the checks and the launch, and returns the message key for how it went. */
    static String launch(BlockState state, ServerLevel level, BlockPos helm) {
        if (state.getValue(LAUNCHED)) {
            return "under_way";
        }
        BlockPos spawn = level.getSharedSpawnPos();
        BlockPos from = spawn.offset(-WEST_REACH, -BELOW_SPAWN, -REACH);
        BlockPos to = spawn.offset(REACH, ABOVE_SPAWN, REACH);
        if (!inBox(helm, from, to)) {
            return "not_aboard";
        }
        BlockState battery = RelicSystems.RelicComputer.batteryNear(level, helm);
        if (battery == null || !battery.getValue(RelicSystems.RelicBattery.REPAIRED)) {
            return "no_power";
        }
        if (!contains(level, from, to, RelicThruster.BLOCK.get())) {
            return "no_thruster";
        }
        if (cabinFlooded(level, spawn)) {
            return "flooded";
        }
        level.setBlockAndUpdate(helm, state.setValue(LAUNCHED, true));
        String box = from.getX() + " " + from.getY() + " " + from.getZ() + " " + to.getX() + " " + to.getY() + " " + to.getZ();
        for (String plant : SEA_PLANTS) {
            run(level, "fill " + box + " minecraft:water replace " + plant);
        }
        // Water in the box would come along as part of the ship, so it is drained for the
        // assembly and put back around the saucer straight after.
        run(level, "fill " + box + " minecraft:air replace minecraft:water");
        run(level, "sable assemble area " + box);
        run(level, "fill " + box + " minecraft:water replace minecraft:air");
        for (ServerPlayer player : level.players()) {
            if (player.blockPosition().closerThan(spawn, CREW_REACH)) {
                Chapter1.award(player, Chapter1.LAUNCH);
            }
        }
        level.playSound(null, helm, SoundEvents.BEACON_ACTIVATE, SoundSource.BLOCKS, 1.0f, 0.6f);
        return "launch";
    }

    private static boolean inBox(BlockPos pos, BlockPos from, BlockPos to) {
        return pos.getX() >= from.getX() && pos.getX() <= to.getX() && pos.getY() >= from.getY() && pos.getY() <= to.getY()
                && pos.getZ() >= from.getZ() && pos.getZ() <= to.getZ();
    }

    private static boolean contains(Level level, BlockPos from, BlockPos to, Block block) {
        for (BlockPos p : BlockPos.betweenClosed(from, to)) {
            if (level.getBlockState(p).is(block)) {
                return true;
            }
        }
        return false;
    }

    private static boolean cabinFlooded(Level level, BlockPos spawn) {
        for (BlockPos p : BlockPos.betweenClosed(spawn.offset(-CABIN_RADIUS, 0, -CABIN_RADIUS),
                spawn.offset(CABIN_RADIUS, CABIN_HEIGHT - 1, CABIN_RADIUS))) {
            int dx = p.getX() - spawn.getX();
            int dz = p.getZ() - spawn.getZ();
            if (dx * dx + dz * dz <= CABIN_RADIUS * CABIN_RADIUS && level.getFluidState(p).is(Fluids.WATER)) {
                return true;
            }
        }
        return false;
    }

    private static void run(ServerLevel level, String command) {
        MinecraftServer server = level.getServer();
        server.getCommands().performPrefixedCommand(
                server.createCommandSourceStack().withLevel(level).withSuppressedOutput().withPermission(4), command);
    }
}
