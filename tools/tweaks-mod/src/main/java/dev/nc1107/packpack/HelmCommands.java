package dev.nc1107.packpack;

import com.google.gson.JsonArray;
import com.google.gson.JsonObject;
import com.mojang.brigadier.arguments.DoubleArgumentType;
import com.mojang.brigadier.arguments.StringArgumentType;
import com.mojang.brigadier.builder.LiteralArgumentBuilder;
import com.mojang.brigadier.context.CommandContext;
import dev.ryanhcode.sable.sublevel.ServerSubLevel;
import net.minecraft.commands.CommandSourceStack;
import net.minecraft.commands.Commands;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.nbt.CompoundTag;
import net.minecraft.network.chat.Component;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.level.block.LeverBlock;
import net.minecraft.world.level.block.entity.BlockEntity;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.phys.Vec3;
import net.neoforged.bus.api.SubscribeEvent;
import net.neoforged.fml.common.EventBusSubscriber;
import net.neoforged.neoforge.event.RegisterCommandsEvent;

import java.util.ArrayList;
import java.util.Comparator;
import java.util.HashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Optional;
import java.util.Set;
import java.util.UUID;

/**
 * "/packpack helm ..." for tests and for anyone driving the helm without a client, all at op level 2:
 * <ul>
 * <li>launch does what a right-click on the nearest relic helm does, and status says which checks pass (before the
 * launch the launch checks, after it the state of the ship's own parts);</li>
 * <li>readout prints what the action bar would show;</li>
 * <li>set governor|mode|clearance|hold overrides what the telegraph levers say, for the negative control and the tests;</li>
 * <li>key presses or releases a key of the ship's wheel and lever sets a telegraph lever, so a test drives the same
 * redstone link networks a player does.</li>
 * </ul>
 */
@EventBusSubscriber(modid = PackPackTweaks.MOD_ID)
public final class HelmCommands {
    private static final ResourceLocation WHEEL = ResourceLocation.parse("packpack_tweaks:ship_wheel");
    private static final ResourceLocation REDSTONE_LINK = ResourceLocation.parse("create:redstone_link");
    private static final ResourceLocation PROPELLER = ResourceLocation.parse("create_submarine:submarine_propeller");
    /** GLFW key codes of the wheel's six keys. */
    private static final Map<String, Integer> KEYS = Map.of("W", 87, "S", 83, "A", 65, "D", 68, "SPACE", 32, "LSHIFT", 340, "X", 88);
    /** A press that is already down is refused until it is released, so a test that forgets a release finds out. */
    private static final Set<String> PRESSED = new HashSet<>();
    private static final int CELL_SAMPLE = 60;

    /** A helm in the world, and the ship it is on if it has been launched. */
    private record Found(BlockPos pos, UUID ship, double distanceSqr) {
    }

    private HelmCommands() {
    }

    /** Keys held down belong to the server that pressed them. */
    static void forget() {
        PRESSED.clear();
    }

    @SubscribeEvent
    public static void onCommands(RegisterCommandsEvent event) {
        LiteralArgumentBuilder<CommandSourceStack> set = Commands.literal("set")
                .then(Commands.literal("governor")
                        .then(Commands.literal("on").executes(c -> withHelm(c, h -> h.overrideGovernor(true))))
                        .then(Commands.literal("off").executes(c -> withHelm(c, h -> h.overrideGovernor(false))))
                        .then(Commands.literal("lever").executes(c -> withHelm(c, h -> h.overrideGovernor(null)))))
                .then(Commands.literal("mode")
                        .then(Commands.literal("follow").executes(c -> withHelm(c, h -> h.overrideMode(HelmBlockEntity.FOLLOW))))
                        .then(Commands.literal("hold").executes(c -> withHelm(c, h -> h.overrideMode(HelmBlockEntity.HOLD))))
                        .then(Commands.literal("lever").executes(c -> withHelm(c, h -> h.overrideMode(null)))))
                .then(Commands.literal("dock")
                        .then(Commands.literal("on").executes(c -> withHelm(c, h -> h.setDock(true))))
                        .then(Commands.literal("off").executes(c -> withHelm(c, h -> h.setDock(false)))))
                .then(Commands.literal("clearance").then(Commands.argument("blocks", DoubleArgumentType.doubleArg(0, 100))
                        .executes(c -> withHelm(c, h -> h.setClearance(DoubleArgumentType.getDouble(c, "blocks"))))))
                .then(Commands.literal("hold").then(Commands.argument("metres", DoubleArgumentType.doubleArg(0, 1000))
                        .executes(c -> withHelm(c, h -> h.setHoldDepth(DoubleArgumentType.getDouble(c, "metres"))))));
        event.getDispatcher().register(Commands.literal("packpack").requires(source -> source.hasPermission(2))
                .then(Commands.literal("helm")
                        .then(Commands.literal("launch").executes(HelmCommands::launch))
                        .then(Commands.literal("status").executes(HelmCommands::status))
                        .then(Commands.literal("readout").executes(HelmCommands::readout))
                        .then(Commands.literal("wheel").executes(HelmCommands::wheel))
                        .then(set)
                        .then(Commands.literal("key")
                                .then(Commands.literal("press").then(Commands.argument("key", StringArgumentType.word())
                                        .executes(c -> key(c, true))))
                                .then(Commands.literal("release").then(Commands.argument("key", StringArgumentType.word())
                                        .executes(c -> key(c, false)))))
                        .then(Commands.literal("lever").then(Commands.argument("order", StringArgumentType.word())
                                .then(Commands.literal("on").executes(c -> lever(c, true)))
                                .then(Commands.literal("off").executes(c -> lever(c, false)))))));
    }

    private static int launch(CommandContext<CommandSourceStack> context) {
        CommandSourceStack source = context.getSource();
        Optional<Found> helm = nearestHelm(source);
        if (helm.isEmpty()) {
            source.sendFailure(Component.literal("no relic helm found"));
            return 0;
        }
        ServerLevel level = source.getLevel();
        BlockState state = level.getBlockState(helm.get().pos());
        RelicHelm.Result result = RelicHelm.launch(state, level, helm.get().pos());
        JsonObject json = new JsonObject();
        json.addProperty("result", result.key());
        json.addProperty("launched", result.launched());
        json.addProperty("message", result.message().getString());
        source.sendSuccess(() -> Component.literal(json.toString()), false);
        return result.launched() ? 1 : 0;
    }

    private static int status(CommandContext<CommandSourceStack> context) {
        CommandSourceStack source = context.getSource();
        Optional<Found> helm = nearestHelm(source);
        if (helm.isEmpty()) {
            source.sendFailure(Component.literal("no relic helm found"));
            return 0;
        }
        ServerLevel level = source.getLevel();
        BlockPos pos = helm.get().pos();
        JsonObject json = new JsonObject();
        json.add("helm", ShipJson.array(new int[]{pos.getX(), pos.getY(), pos.getZ()}));
        json.addProperty("ship", helm.get().ship() == null ? null : helm.get().ship().toString());
        BlockPos origin = StartStorage.origin(level);
        BlockPos worldSpawn = level.getSharedSpawnPos();
        json.add("origin", ShipJson.array(new int[]{origin.getX(), origin.getY(), origin.getZ()}));
        json.add("world_spawn", ShipJson.array(new int[]{worldSpawn.getX(), worldSpawn.getY(), worldSpawn.getZ()}));
        LaunchedSub.locate(level).ifPresent(sub -> {
            JsonObject known = new JsonObject();
            known.addProperty("ship", sub.ship().toString());
            known.addProperty("live", sub.live());
            sub.position().ifPresent(at -> known.add("position", ShipJson.array(new double[]{at.x, at.y, at.z})));
            json.add("launched_sub", known);
        });
        boolean launched = level.getBlockState(pos).getValue(RelicHelm.LAUNCHED);
        json.addProperty("launched", launched);
        json.addProperty("ships", LaunchedSub.shipIds(level).size());
        ServerSubLevel ship = shipOf(level, source, helm.get());
        List<RelicHelm.Check> checkList = ship != null ? RelicHelm.shipChecks(level, ship, pos) : RelicHelm.checks(level, pos);
        JsonArray checks = new JsonArray();
        boolean ready = true;
        for (RelicHelm.Check check : checkList) {
            JsonObject entry = new JsonObject();
            entry.addProperty("name", check.name());
            entry.addProperty("ok", check.ok());
            entry.addProperty("detail", check.detail());
            checks.add(entry);
            ready &= check.ok();
        }
        json.add("checks", checks);
        json.addProperty("ready", ready && !launched);
        if (ship != null) {
            json.addProperty("underway", ready);
        }
        if (level.getBlockEntity(pos) instanceof HelmBlockEntity entity) {
            json.add("helm_state", helmState(entity, level, ship));
        }
        source.sendSuccess(() -> Component.literal(json.toString()), false);
        return 1;
    }

    private static JsonObject helmState(HelmBlockEntity entity, ServerLevel level, ServerSubLevel ship) {
        JsonObject out = new JsonObject();
        out.addProperty("mode", entity.mode());
        out.addProperty("governor_on", entity.governorOn());
        out.addProperty("governor_limit", entity.governorState().limit());
        out.addProperty("launching", entity.launching());
        out.addProperty("battery_repaired", entity.batteryRepaired());
        out.addProperty("servo_active", entity.servoActive());
        out.addProperty("links", entity.linkCount());
        out.addProperty("live_inertia", Double.isNaN(entity.liveInertia()) ? -1 : entity.liveInertia());
        JsonObject dock = new JsonObject();
        dock.addProperty("on", entity.dockOn());
        dock.addProperty("phase", entity.dockState().phase().key());
        dock.addProperty("distance", Double.isNaN(entity.dockState().distance()) ? -1 : entity.dockState().distance());
        dock.addProperty("plan_contacts", entity.planContacts());
        dock.addProperty("plan_gap", entity.planGap());
        dock.addProperty("plan_lift", entity.planLift());
        dock.addProperty("plan_way", entity.planWay());
        dock.add("off_berth", ShipJson.array(entity.offBerth()));
        if (ship != null && entity.dockOn()) {
            dock.add("hull_overlap", cells(level, entity.hullContacts(level, ship, 0)));
            dock.add("hull_touching", cells(level, entity.hullContacts(level, ship, 1)));
            dock.add("hull_plants", cells(level, entity.plantsInHull(level, ship)));
            dock.add("near_anything", cells(level, entity.anythingNear(level, ship, 2)));
            dock.add("plan_blockers", cells(level, entity.planBlockers(level, ship)));
        }
        out.add("dock", dock);
        JsonObject diag = new JsonObject();
        entity.servoDiag().forEach(diag::addProperty);
        out.add("servo", diag);
        JsonObject orders = new JsonObject();
        entity.orders().forEach(orders::addProperty);
        out.add("orders", orders);
        return out;
    }

    /** The first few cells of a list, with how many there are, for a test to read. */
    private static JsonObject cells(ServerLevel level, List<BlockPos> cells) {
        JsonObject out = new JsonObject();
        out.addProperty("count", cells.size());
        JsonArray sample = new JsonArray();
        cells.stream().limit(CELL_SAMPLE).forEach(cell -> sample.add(cell.toShortString() + " " + BuiltInRegistries.BLOCK.getKey(level.getBlockState(cell).getBlock())));
        out.add("sample", sample);
        JsonObject kinds = new JsonObject();
        cells.stream().map(cell -> BuiltInRegistries.BLOCK.getKey(level.getBlockState(cell).getBlock()).toString())
                .collect(java.util.stream.Collectors.groupingBy(id -> id, java.util.TreeMap::new, java.util.stream.Collectors.counting()))
                .forEach(kinds::addProperty);
        out.add("kinds", kinds);
        return out;
    }

    private static int readout(CommandContext<CommandSourceStack> context) {
        CommandSourceStack source = context.getSource();
        Optional<Found> helm = nearestHelm(source);
        ServerPlayer player = source.getPlayer();
        if (helm.isEmpty() || !(source.getLevel().getBlockEntity(helm.get().pos()) instanceof HelmBlockEntity entity)) {
            source.sendFailure(Component.literal("no relic helm found"));
            return 0;
        }
        String text = entity.readoutText(player);
        source.sendSuccess(() -> Component.literal(text), false);
        return 1;
    }

    @FunctionalInterface
    private interface HelmAction {
        void run(HelmBlockEntity helm);
    }

    private static int withHelm(CommandContext<CommandSourceStack> context, HelmAction action) {
        CommandSourceStack source = context.getSource();
        Optional<Found> helm = nearestHelm(source);
        if (helm.isEmpty() || !(source.getLevel().getBlockEntity(helm.get().pos()) instanceof HelmBlockEntity entity)) {
            source.sendFailure(Component.literal("no relic helm found"));
            return 0;
        }
        action.run(entity);
        source.sendSuccess(() -> Component.literal("ok"), false);
        return 1;
    }

    /** The orders the wheel is holding now: "wheel holds PORT AHEAD, steering -1". */
    private static int wheel(CommandContext<CommandSourceStack> context) {
        CommandSourceStack source = context.getSource();
        ServerSubLevel ship = nearestShip(source);
        BlockEntity found = ship == null ? null : ShipParts.first(source.getLevel(), ship, WHEEL);
        if (!(found instanceof ShipWheelBlockEntity wheel)) {
            source.sendFailure(Component.literal("no ship's wheel on a ship near here"));
            return 0;
        }
        String held = String.join(" ", wheel.held());
        source.sendSuccess(() -> Component.literal("wheel holds " + held + ", steering " + WheelKeys.steer(wheel.mask())), false);
        return 1;
    }

    private static int key(CommandContext<CommandSourceStack> context, boolean press) {
        CommandSourceStack source = context.getSource();
        String name = StringArgumentType.getString(context, "key").toUpperCase(Locale.ROOT);
        Integer glfw = KEYS.get(name);
        if (glfw == null) {
            source.sendFailure(Component.literal("expected one of " + new java.util.TreeSet<>(KEYS.keySet()) + ", got " + name));
            return 0;
        }
        ServerLevel level = source.getLevel();
        ServerSubLevel ship = nearestShip(source);
        BlockEntity found = ship == null ? null : ShipParts.first(level, ship, WHEEL);
        if (!(found instanceof ShipWheelBlockEntity wheel)) {
            source.sendFailure(Component.literal("no ship's wheel on a ship near here"));
            return 0;
        }
        String id = wheel.getBlockPos().asLong() + ":" + name;
        if (press && !PRESSED.add(id)) {
            source.sendFailure(Component.literal(name + " is already pressed; release it first"));
            return 0;
        }
        if (!press) {
            PRESSED.remove(id);
        }
        if (press) {
            wheel.pressKey(glfw);
        } else {
            wheel.releaseKey(glfw);
        }
        source.sendSuccess(() -> Component.literal((press ? "pressed " : "released ") + name), false);
        return 1;
    }

    /** Sets the telegraph lever that sits next to the redstone link transmitting an order's frequency. */
    private static int lever(CommandContext<CommandSourceStack> context, boolean on) {
        CommandSourceStack source = context.getSource();
        String order = StringArgumentType.getString(context, "order").toUpperCase(Locale.ROOT);
        if (!HelmBlockEntity.INPUTS.contains(order)) {
            source.sendFailure(Component.literal("expected one of " + HelmBlockEntity.INPUTS + ", got " + order));
            return 0;
        }
        ServerLevel level = source.getLevel();
        ServerSubLevel ship = nearestShip(source);
        if (ship == null) {
            source.sendFailure(Component.literal("no ship near here"));
            return 0;
        }
        String[] frequency = HelmConstants.frequency(order);
        for (BlockEntity link : ShipParts.withBlock(level, ship, REDSTONE_LINK)) {
            CompoundTag tag = link.saveWithoutMetadata(level.registryAccess());
            if (!tag.getCompound("FrequencyFirst").getString("id").equals(frequency[0])
                    || !tag.getCompound("FrequencyLast").getString("id").equals(frequency[1])) {
                continue;
            }
            for (Direction direction : Direction.values()) {
                BlockPos at = link.getBlockPos().relative(direction);
                BlockState state = level.getBlockState(at);
                if (state.getBlock() instanceof LeverBlock lever) {
                    if (state.getValue(LeverBlock.POWERED) != on) {
                        lever.pull(state, level, at, null);
                    }
                    source.sendSuccess(() -> Component.literal(order + " lever " + (on ? "on" : "off") + " at " + at.toShortString()), false);
                    return 1;
                }
            }
        }
        source.sendFailure(Component.literal("no lever transmits " + order + " on this ship"));
        return 0;
    }

    private static ServerSubLevel nearestShip(CommandSourceStack source) {
        List<ServerSubLevel> ships = ShipSense.select(source.getLevel(), source.getPosition(), "nearest");
        return ships.isEmpty() ? null : ships.get(0);
    }

    private static ServerSubLevel shipOf(ServerLevel level, CommandSourceStack source, Found found) {
        return found.ship() == null ? null : ShipSense.select(level, source.getPosition(), found.ship().toString()).stream().findFirst().orElse(null);
    }

    /** The helm closest to the command source: in the start sub's footprint, or on any loaded ship. */
    private static Optional<Found> nearestHelm(CommandSourceStack source) {
        ServerLevel level = source.getLevel();
        Vec3 from = source.getPosition();
        Start start = StartStorage.current(level.getServer());
        BlockPos origin = StartStorage.origin(level);
        Start.IntBox box = start.launchBox().offset(origin);
        List<Found> found = new ArrayList<>();
        for (BlockPos pos : BlockPos.betweenClosed(box.min(), box.max())) {
            if (level.getBlockState(pos).is(RelicHelm.BLOCK.get())) {
                found.add(new Found(pos.immutable(), null, pos.getCenter().distanceToSqr(from)));
            }
        }
        for (ServerSubLevel ship : ShipSense.select(level, from, "all")) {
            BlockPos plotPos = ShipSense.helmPos(level, ship);
            if (plotPos != null) {
                Vec3 world = ship.logicalPose().transformPosition(plotPos.getCenter());
                found.add(new Found(plotPos, ship.getUniqueId(), world.distanceToSqr(from)));
            }
        }
        return found.stream().min(Comparator.comparingDouble(Found::distanceSqr));
    }

    /** The count of propeller blocks on a ship, which the status command reports against the screw's nine. */
    static int propellers(ServerLevel level, ServerSubLevel ship) {
        var block = BuiltInRegistries.BLOCK.getOptional(PROPELLER);
        if (block.isEmpty()) {
            return 0;
        }
        var b = ship.getPlot().getBoundingBox();
        int count = 0;
        BlockPos.MutableBlockPos pos = new BlockPos.MutableBlockPos();
        for (int x = b.minX(); x <= b.maxX(); x++) {
            for (int y = b.minY(); y <= b.maxY(); y++) {
                for (int z = b.minZ(); z <= b.maxZ(); z++) {
                    if (level.getBlockState(pos.set(x, y, z)).is(block.get())) {
                        count++;
                    }
                }
            }
        }
        return count;
    }
}
