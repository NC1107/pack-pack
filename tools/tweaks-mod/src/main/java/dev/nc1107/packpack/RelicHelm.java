package dev.nc1107.packpack;

import com.mojang.brigadier.exceptions.CommandSyntaxException;
import com.mojang.logging.LogUtils;
import com.simibubi.create.content.kinetics.base.KineticBlockEntity;
import dev.ryanhcode.sable.sublevel.ServerSubLevel;
import net.minecraft.ChatFormatting;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.core.registries.Registries;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.network.chat.Component;
import net.minecraft.network.chat.MutableComponent;
import net.minecraft.server.MinecraftServer;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.sounds.SoundEvents;
import net.minecraft.sounds.SoundSource;
import net.minecraft.world.InteractionResult;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.item.BlockItem;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.TooltipFlag;
import net.minecraft.world.item.context.BlockPlaceContext;
import net.minecraft.world.level.Level;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.EntityBlock;
import net.minecraft.world.level.block.HorizontalDirectionalBlock;
import net.minecraft.world.level.block.entity.BlockEntity;
import net.minecraft.world.level.block.entity.BlockEntityTicker;
import net.minecraft.world.level.block.entity.BlockEntityType;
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
import net.neoforged.neoforge.registries.DeferredHolder;
import net.neoforged.neoforge.registries.DeferredItem;
import net.neoforged.neoforge.registries.DeferredRegister;

import com.mojang.serialization.MapCodec;

import org.slf4j.Logger;

import java.util.ArrayList;
import java.util.List;
import java.util.Optional;
import java.util.Set;
import java.util.UUID;

/**
 * The start sub's helm, the chapter 1 launch. Once the relic battery is repaired, a relic thruster is
 * aboard and the cabin is dry, it frees the saucer from the bottom: everything in its footprint
 * becomes one Sable ship, which the thruster can drive. The footprint, the cabin, the thruster's
 * cradle and the screw come from the command storage packpack:start ({@link StartStorage}); a world
 * made before that has the saucer's fixed box ({@link Start#LEGACY}).
 */
public final class RelicHelm {
    private static final DeferredRegister.Blocks BLOCKS = DeferredRegister.createBlocks(PackPackTweaks.MOD_ID);
    private static final DeferredRegister<BlockEntityType<?>> BLOCK_ENTITIES =
            DeferredRegister.create(Registries.BLOCK_ENTITY_TYPE, PackPackTweaks.MOD_ID);

    /** Players this close to the origin when she launches are aboard. */
    private static final double CREW_REACH = 24.0;
    private static final Logger LOGGER = LogUtils.getLogger();
    private static final ResourceLocation PROPELLER = ResourceLocation.parse("create_submarine:submarine_propeller");

    public static final BooleanProperty LAUNCHED = BooleanProperty.create("launched");

    /**
     * How the test probe (`/packpack probe assembly`) makes the launch's assembly go wrong. SKIPPED does nothing, as a
     * Sable error before it moved anything would; the others let the assembly run for real and then make the launch
     * read one of its three conditions as failed, so each is shown to be read and acted on after a ship was made.
     */
    enum AssemblyFault { NONE, SKIPPED, COMMAND_FAILS, NO_SHIP, HELM_STAYS }

    static volatile AssemblyFault assemblyFault = AssemblyFault.NONE;

    public static final DeferredBlock<HelmBlock> BLOCK = BLOCKS.register("relic_helm", () -> new HelmBlock(
            BlockBehaviour.Properties.of()
                    .mapColor(MapColor.COLOR_BLACK)
                    .strength(50.0f, 1200.0f)
                    .sound(SoundType.NETHERITE_BLOCK)));

    public static final DeferredItem<BlockItem> ITEM = PackPackItems.ITEMS.register("relic_helm", () -> new HelmItem(BLOCK.get(), new Item.Properties()));

    /** The helm's item says it is where the launch is checked, since nothing else in the cabin does. */
    static final class HelmItem extends BlockItem {
        HelmItem(Block block, Properties properties) {
            super(block, properties);
        }

        @Override
        public void appendHoverText(ItemStack stack, TooltipContext context, List<Component> lines, TooltipFlag flag) {
            for (String key : DriveTooltip.HELM_LINES) {
                lines.add(Component.translatable(key).withStyle(ChatFormatting.GRAY));
            }
        }
    }

    @SuppressWarnings("DataFlowIssue")
    public static final DeferredHolder<BlockEntityType<?>, BlockEntityType<HelmBlockEntity>> BLOCK_ENTITY =
            BLOCK_ENTITIES.register("relic_helm", () -> BlockEntityType.Builder.of(HelmBlockEntity::new, BLOCK.get()).build(null));

    private RelicHelm() {
    }

    public static void register(IEventBus modBus) {
        BLOCKS.register(modBus);
        BLOCK_ENTITIES.register(modBus);
    }

    public static final class HelmBlock extends HorizontalDirectionalBlock implements EntityBlock {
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
        public BlockEntity newBlockEntity(BlockPos pos, BlockState state) {
            return new HelmBlockEntity(pos, state);
        }

        @Override
        public <T extends BlockEntity> BlockEntityTicker<T> getTicker(Level level, BlockState state, BlockEntityType<T> type) {
            if (level.isClientSide || type != BLOCK_ENTITY.get()) {
                return null;
            }
            return (l, p, s, be) -> ((HelmBlockEntity) be).serverTick((ServerLevel) l);
        }

        /** Before the launch the helm launches; after it, it switches the player's action bar readout on or off. */
        @Override
        protected InteractionResult useWithoutItem(BlockState state, Level level, BlockPos pos, Player player, BlockHitResult hit) {
            if (level instanceof ServerLevel server) {
                if (state.getValue(LAUNCHED) && player instanceof ServerPlayer reader && server.getBlockEntity(pos) instanceof HelmBlockEntity helm) {
                    boolean on = helm.toggleReadout(reader);
                    player.displayClientMessage(Component.translatable("message.packpack_tweaks.helm." + (on ? "readout_on" : "readout_off")), true);
                } else {
                    Result result = launch(state, server, pos);
                    if (!result.launched() && !result.key().equals("under_way")) {
                        showGaps(player, server, pos);
                    }
                    player.displayClientMessage(result.message(), false);
                }
            }
            return InteractionResult.sidedSuccess(level.isClientSide);
        }
    }

    /** The action bar line that lists every part the launch still lacks. */
    private static void showGaps(Player player, ServerLevel level, BlockPos helm) {
        List<Result> failures = new ArrayList<>();
        for (Check check : checks(level, helm)) {
            if (!check.ok()) {
                failures.add(check.failure());
            }
        }
        List<HelmGate.Gap> gaps = HelmGate.gaps(failures);
        if (gaps.isEmpty()) {
            return;
        }
        MutableComponent parts = Component.empty();
        for (int i = 0; i < gaps.size(); i++) {
            if (i > 0) {
                parts.append(", ");
            }
            parts.append(Component.translatable(gaps.get(i).key(), gaps.get(i).args().toArray()));
        }
        player.displayClientMessage(Component.translatable("message.packpack_tweaks.helm.missing", parts), true);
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
        BlockPos origin = StartStorage.origin(level);
        BlockPos from = start.launchBox().offset(origin).min();
        BlockPos to = start.launchBox().offset(origin).max();
        List<Check> checks = new ArrayList<>();
        checks.add(new Check("aboard", start.launchBox().offset(origin).contains(helm), new Result("not_aboard"), "helm " + helm.toShortString()));
        BlockState battery = RelicSystems.RelicComputer.batteryNear(level, helm);
        checks.add(new Check("battery_repaired", battery != null && battery.getValue(RelicSystems.RelicBattery.REPAIRED),
                new Result("no_power"), battery == null ? "no battery in reach" : battery.toString()));
        checks.add(thrusterCheck(level, start, origin, from, to));
        start.screw().ifPresent(centre -> checks.add(screwCheck(level, origin.offset(centre))));
        checks.add(doorCheck(level, start.door().map(origin::offset), from, to));
        checks.add(new Check("cabin_dry", !cabinFlooded(level, start, origin), new Result("flooded"), ""));
        checks.add(hullRatedCheck(level, from, to));
        return checks;
    }

    /** The checks on a ship that has launched, read from its plot: what the status command reports under way. */
    static List<Check> shipChecks(ServerLevel level, ServerSubLevel ship, BlockPos helm) {
        List<Check> checks = new ArrayList<>();
        Result none = new Result("under_way");
        checks.add(new Check("launched", level.getBlockState(helm).getValue(LAUNCHED), none, "ship " + ship.getUniqueId()));
        BlockState battery = RelicSystems.RelicComputer.batteryNear(level, helm);
        checks.add(new Check("battery_repaired", battery != null && battery.getValue(RelicSystems.RelicBattery.REPAIRED), none,
                battery == null ? "no battery in reach" : battery.toString()));
        BlockEntity thruster = ShipParts.first(level, ship, BuiltInRegistries.BLOCK.getKey(RelicThruster.BLOCK.get()));
        boolean spinning = thruster instanceof KineticBlockEntity kinetic && Math.abs(kinetic.getSpeed()) > 0;
        checks.add(new Check("thruster_running", spinning, none, thruster == null ? "no thruster aboard"
                : thruster instanceof KineticBlockEntity k ? k.getSpeed() + " rpm at " + thruster.getBlockPos().toShortString() : "not kinetic"));
        int blades = HelmCommands.propellers(level, ship);
        checks.add(new Check("screw", blades == Start.SCREW_BLADES, none, blades + "/" + Start.SCREW_BLADES + " propellers aboard"));
        BlockEntity computer = ShipParts.first(level, ship, DeepSeas.COMPUTER);
        checks.add(new Check("computer", computer != null, none, computer == null ? "no onboard computer"
                : DeepSeas.read(level, computer).toString()));
        boolean dry = !wet(level, ship);
        checks.add(new Check("cabin_dry", dry, none, dry ? "no water in the plot" : "water in the plot"));
        BlockEntity entity = level.getBlockEntity(helm);
        int links = entity instanceof HelmBlockEntity h ? h.linkCount() : 0;
        checks.add(new Check("links", links == HelmBlockEntity.INPUTS.size() + 1, none, links + " links in the redstone networks"));
        return checks;
    }

    private static boolean wet(ServerLevel level, ServerSubLevel ship) {
        var b = ship.getPlot().getBoundingBox();
        BlockPos.MutableBlockPos pos = new BlockPos.MutableBlockPos();
        for (int x = b.minX(); x <= b.maxX(); x++) {
            for (int y = b.minY(); y <= b.maxY(); y++) {
                for (int z = b.minZ(); z <= b.maxZ(); z++) {
                    if (level.getFluidState(pos.set(x, y, z)).is(Fluids.WATER)) {
                        return true;
                    }
                }
            }
        }
        return false;
    }

    private static Check thrusterCheck(ServerLevel level, Start start, BlockPos origin, BlockPos from, BlockPos to) {
        Block thruster = RelicThruster.BLOCK.get();
        if (start.cradle().isEmpty()) {
            boolean aboard = contains(level, from, to, thruster);
            return new Check("thruster", aboard, new Result("no_thruster"), aboard ? "aboard" : "none in the box");
        }
        BlockPos cradle = origin.offset(start.cradle().get());
        boolean seated = level.getBlockState(cradle).is(thruster);
        Result failure = contains(level, from, to, thruster) ? new Result("thruster_not_seated") : new Result("no_thruster");
        return new Check("thruster", seated, failure, "cradle " + cradle.toShortString());
    }

    private static Check screwCheck(ServerLevel level, BlockPos centre) {
        int blades = bladesAt(level, centre);
        return new Check("screw", blades == Start.SCREW_BLADES, new Result("screw_incomplete", blades + "/" + Start.SCREW_BLADES),
                blades + "/" + Start.SCREW_BLADES + " propellers at " + centre.toShortString());
    }

    /**
     * Deep Seas floods a compartment that an open door joins to the sea, and the water's weight then crushes what is in it:
     * a launch with the side airlock's outer door open broke the sub up twice in the 2026-12-05 playtest. Before the launch
     * the sea cannot come through a door or a hatch (water does not flow into one), so nothing shows the leak until she is
     * a ship. The relic door holds the sea back open or shut (RelicDoorSealMixin), but a door a player adds does not, and
     * a sub that leaves with her side door swinging is not how a crew sets out, so every open door against the sea counts.
     */
    private static Check doorCheck(Level level, Optional<BlockPos> sideDoor, BlockPos from, BlockPos to) {
        List<BlockPos> open = HullOpenings.openToSea(level, from, to);
        MutableComponent names = Component.empty();
        List<String> where = new ArrayList<>();
        for (int i = 0; i < open.size(); i++) {
            BlockPos door = open.get(i);
            if (i > 0) {
                names.append(", ");
            }
            names.append(sideDoor.filter(door::equals).isPresent()
                    ? Component.translatable("message.packpack_tweaks.helm.door.side_door")
                    : Component.translatable("message.packpack_tweaks.helm.door.at", door.getX(), door.getY(), door.getZ()));
            where.add(door.toShortString());
        }
        return new Check("doors_shut", open.isEmpty(), new Result("door_open", names),
                open.isEmpty() ? "no door open to the sea" : "open to the sea: " + String.join("; ", where));
    }

    private static Check hullRatedCheck(Level level, BlockPos from, BlockPos to) {
        Optional<HullRatings.Weak> weak = HullRatings.weakest(level, from, to);
        if (weak.isEmpty()) {
            return new Check("hull_rated", true, new Result("hull_unrated"), "every block on the outside is rated for the depth");
        }
        HullRatings.Weak block = weak.get();
        BlockPos at = block.pos();
        return new Check("hull_rated", false, new Result("hull_unrated", block.state().getBlock().getName(), at.getX(), at.getY(), at.getZ(),
                block.rating(), block.depth()), block.state().getBlock().getName().getString() + " at " + at.toShortString()
                + " is rated " + block.rating() + " m, the sea there is " + block.depth() + " m");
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
        BlockPos origin = StartStorage.origin(level);
        BlockPos from = start.launchBox().offset(origin).min();
        BlockPos to = start.launchBox().offset(origin).max();
        LaunchSnapshot snapshot = LaunchSnapshot.of(level, from, to);
        level.setBlockAndUpdate(helm, state.setValue(LAUNCHED, true));
        String box = from.getX() + " " + from.getY() + " " + from.getZ() + " " + to.getX() + " " + to.getY() + " " + to.getZ();
        LeftBehind leftBehind = LeftBehind.lift(level, from, to);
        // Water in the box would come along as part of the ship, so it is drained for the
        // assembly and put back around the saucer straight after.
        run(level, "fill " + box + " minecraft:air replace minecraft:water");
        Set<UUID> shipsBefore = LaunchedSub.shipIds(level);
        Assembly assembly = assemble(level, box, helm, shipsBefore);
        if (!assembly.worked()) {
            int restored = snapshot.restore(level, assembly.made());
            LOGGER.warn("The launch made no ship from the box {}: the sub is as it was, {} blocks put back, {} ships removed", box, restored,
                    assembly.made().size());
            return new Result("launch_failed");
        }
        run(level, "fill " + box + " minecraft:water replace minecraft:air");
        leftBehind.putBack(level);
        LaunchGuard.shipsAppeared(level);
        LaunchedSub.record(level, shipsBefore);
        for (ServerPlayer player : level.players()) {
            if (player.blockPosition().closerThan(origin, CREW_REACH)) {
                Chapter1.award(player, Chapter1.LAUNCH);
            }
        }
        level.playSound(null, helm, SoundEvents.BEACON_ACTIVATE, SoundSource.BLOCKS, 1.0f, 0.6f);
        return new Result("launch");
    }

    /** What the assembly did: whether a ship really came out of the box, and the ships it made on the way. */
    private record Assembly(boolean worked, List<ServerSubLevel> made) {
    }

    /**
     * Runs the assembly and reads it by what it left behind, not by what the command said: the command worked, a ship is
     * new in the level and the helm left its place. A command that threw after moving some blocks still counts as failed
     * with the ship it made, which the caller removes.
     */
    private static Assembly assemble(ServerLevel level, String box, BlockPos helm, Set<UUID> shipsBefore) {
        AssemblyFault fault = assemblyFault;
        if (fault == AssemblyFault.SKIPPED) {
            return new Assembly(false, List.of());
        }
        boolean commandWorked = runWorked(level, "sable assemble area " + box) && fault != AssemblyFault.COMMAND_FAILS;
        List<ServerSubLevel> made = LaunchedSub.appeared(level, shipsBefore);
        boolean shipExists = !made.isEmpty() && fault != AssemblyFault.NO_SHIP;
        boolean helmLeft = !level.getBlockState(helm).is(BLOCK.get()) && fault != AssemblyFault.HELM_STAYS;
        boolean worked = commandWorked && shipExists && helmLeft;
        if (!worked) {
            LOGGER.warn("Sable's assembly of {}: command worked {}, a new ship {}, the helm left its place {}", box, commandWorked, shipExists, helmLeft);
        }
        return new Assembly(worked, made);
    }

    private static boolean contains(Level level, BlockPos from, BlockPos to, Block block) {
        for (BlockPos p : BlockPos.betweenClosed(from, to)) {
            if (level.getBlockState(p).is(block)) {
                return true;
            }
        }
        return false;
    }

    private static boolean cabinFlooded(Level level, Start start, BlockPos origin) {
        if (start.cabin().isPresent()) {
            Start.IntBox cabin = start.cabin().get().offset(origin);
            for (BlockPos p : BlockPos.betweenClosed(cabin.min(), cabin.max())) {
                if (level.getFluidState(p).is(Fluids.WATER)) {
                    return true;
                }
            }
            return false;
        }
        int r = Start.LEGACY_CABIN_RADIUS;
        for (BlockPos p : BlockPos.betweenClosed(origin.offset(-r, 0, -r), origin.offset(r, Start.LEGACY_CABIN_HEIGHT - 1, r))) {
            int dx = p.getX() - origin.getX();
            int dz = p.getZ() - origin.getZ();
            if (dx * dx + dz * dz <= r * r && level.getFluidState(p).is(Fluids.WATER)) {
                return true;
            }
        }
        return false;
    }

    private static void run(ServerLevel level, String command) {
        runWorked(level, command);
    }

    /**
     * Runs a command as the server, at once, and says whether it worked: one that fails or throws does not. It goes
     * through the dispatcher and not the command queue, which holds a command back until the one that is running
     * (the helm's own test command, an operator's) has finished, so the launch would read its results too early.
     */
    private static boolean runWorked(ServerLevel level, String command) {
        MinecraftServer server = level.getServer();
        try {
            return server.getCommands().getDispatcher().execute(command,
                    server.createCommandSourceStack().withLevel(level).withSuppressedOutput().withPermission(4)) > 0;
        } catch (CommandSyntaxException failed) {
            return false;
        } catch (RuntimeException error) {
            LOGGER.error("The command {} threw", command, error);
            return false;
        }
    }
}
