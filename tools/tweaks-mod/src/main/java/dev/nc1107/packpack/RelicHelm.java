package dev.nc1107.packpack;

import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.resources.ResourceLocation;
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

import java.util.ArrayList;
import java.util.List;
import java.util.Optional;

/**
 * The start sub's helm, the chapter 1 launch. Once the relic battery is repaired, a relic thruster is
 * aboard and the cabin is dry, it frees the saucer from the bottom: everything in its footprint
 * becomes one Sable ship, which the thruster can drive. The footprint, the cabin, the thruster's
 * cradle and the screw come from the command storage packpack:start ({@link StartStorage}); a world
 * made before that has the saucer's fixed box around the spawn below (tests/test_worldgen.py keeps
 * it in step with tools/start_sub.py). The escape pod stays behind, outside the box, as the
 * respawn until a dome is reached.
 */
public final class RelicHelm {
    private static final DeferredRegister.Blocks BLOCKS = DeferredRegister.createBlocks(PackPackTweaks.MOD_ID);
    private static final DeferredRegister.Items ITEMS = DeferredRegister.createItems(PackPackTweaks.MOD_ID);

    /** The old saucer's footprint around the world spawn, which stands on its deck. It reaches out to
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

    private static final ResourceLocation PROPELLER = ResourceLocation.parse("create_submarine:submarine_propeller");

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
                player.displayClientMessage(launch(state, server, pos).message(), false);
            }
            return InteractionResult.sidedSuccess(level.isClientSide);
        }
    }

    /** How a launch went: the message key under message.packpack_tweaks.helm and its arguments. */
    record Result(String key, Object... args) {
        boolean launched() {
            return key.equals("launch");
        }

        Component message() {
            return Component.translatable("message.packpack_tweaks.helm." + key, args);
        }
    }

    /** One launch precondition: the message that explains it when it fails, and a line for the status command. */
    record Check(String name, boolean ok, Result failure, String detail) {
    }

    /** The preconditions in the order they are reported; the launch stops at the first that fails. */
    static List<Check> checks(ServerLevel level, BlockPos helm) {
        Start start = StartStorage.current(level.getServer());
        BlockPos spawn = level.getSharedSpawnPos();
        BlockPos from = start.launchBox().offset(spawn).min();
        BlockPos to = start.launchBox().offset(spawn).max();
        List<Check> checks = new ArrayList<>();
        checks.add(new Check("aboard", start.launchBox().offset(spawn).contains(helm), new Result("not_aboard"), "helm " + helm.toShortString()));
        BlockState battery = RelicSystems.RelicComputer.batteryNear(level, helm);
        checks.add(new Check("battery_repaired", battery != null && battery.getValue(RelicSystems.RelicBattery.REPAIRED),
                new Result("no_power"), battery == null ? "no battery in reach" : battery.toString()));
        checks.add(thrusterCheck(level, start, spawn, from, to));
        start.screw().ifPresent(centre -> checks.add(screwCheck(level, spawn.offset(centre))));
        checks.add(new Check("cabin_dry", !cabinFlooded(level, start, spawn), new Result("flooded"), ""));
        return checks;
    }

    private static Check thrusterCheck(ServerLevel level, Start start, BlockPos spawn, BlockPos from, BlockPos to) {
        Block thruster = RelicThruster.BLOCK.get();
        if (start.cradle().isEmpty()) {
            boolean aboard = contains(level, from, to, thruster);
            return new Check("thruster", aboard, new Result("no_thruster"), aboard ? "aboard" : "none in the box");
        }
        BlockPos cradle = spawn.offset(start.cradle().get());
        boolean seated = level.getBlockState(cradle).is(thruster);
        Result failure = contains(level, from, to, thruster) ? new Result("thruster_not_seated") : new Result("no_thruster");
        return new Check("thruster", seated, failure, "cradle " + cradle.toShortString());
    }

    private static Check screwCheck(ServerLevel level, BlockPos centre) {
        int blades = bladesAt(level, centre);
        return new Check("screw", blades == Start.SCREW_BLADES, new Result("screw_incomplete", blades + "/" + Start.SCREW_BLADES),
                blades + "/" + Start.SCREW_BLADES + " propellers at " + centre.toShortString());
    }

    private static int bladesAt(ServerLevel level, BlockPos centre) {
        Optional<Block> propeller = BuiltInRegistries.BLOCK.getOptional(PROPELLER);
        if (propeller.isEmpty()) {
            return 0;
        }
        int blades = 0;
        for (BlockPos cell : Start.screwCells(centre)) {
            if (level.getBlockState(cell).is(propeller.get())) {
                blades++;
            }
        }
        return blades;
    }

    /** Runs the checks and the launch. */
    static Result launch(BlockState state, ServerLevel level, BlockPos helm) {
        if (state.getValue(LAUNCHED)) {
            return new Result("under_way");
        }
        for (Check check : checks(level, helm)) {
            if (!check.ok()) {
                return check.failure();
            }
        }
        Start start = StartStorage.current(level.getServer());
        BlockPos spawn = level.getSharedSpawnPos();
        BlockPos from = start.launchBox().offset(spawn).min();
        BlockPos to = start.launchBox().offset(spawn).max();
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
        return new Result("launch");
    }

    private static boolean contains(Level level, BlockPos from, BlockPos to, Block block) {
        for (BlockPos p : BlockPos.betweenClosed(from, to)) {
            if (level.getBlockState(p).is(block)) {
                return true;
            }
        }
        return false;
    }

    private static boolean cabinFlooded(Level level, Start start, BlockPos spawn) {
        if (start.cabin().isPresent()) {
            Start.IntBox cabin = start.cabin().get().offset(spawn);
            for (BlockPos p : BlockPos.betweenClosed(cabin.min(), cabin.max())) {
                if (level.getFluidState(p).is(Fluids.WATER)) {
                    return true;
                }
            }
            return false;
        }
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
