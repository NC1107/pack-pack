package dev.nc1107.packpack;

import com.google.gson.JsonArray;
import com.google.gson.JsonObject;
import com.mojang.brigadier.arguments.IntegerArgumentType;
import com.mojang.brigadier.context.CommandContext;
import com.mojang.brigadier.exceptions.CommandSyntaxException;
import com.mojang.logging.LogUtils;
import dev.nc1107.packpack.RescueRules.Source;
import dev.nc1107.packpack.RescueRules.Step;
import dev.nc1107.packpack.RescueRules.Trigger;
import dev.ryanhcode.sable.Sable;
import dev.ryanhcode.sable.mixinterface.entity.entity_sublevel_collision.EntityMovementExtension;
import dev.ryanhcode.sable.sublevel.ServerSubLevel;
import dev.ryanhcode.sable.sublevel.SubLevel;
import net.minecraft.commands.CommandSourceStack;
import net.minecraft.commands.Commands;
import net.minecraft.commands.arguments.EntityArgument;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.network.chat.Component;
import net.minecraft.resources.ResourceKey;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.tags.FluidTags;
import net.minecraft.world.entity.EquipmentSlot;
import net.minecraft.world.level.Level;
import net.minecraft.world.phys.Vec3;
import net.neoforged.bus.api.EventPriority;
import net.neoforged.bus.api.SubscribeEvent;
import net.neoforged.fml.common.EventBusSubscriber;
import net.neoforged.neoforge.event.RegisterCommandsEvent;
import net.neoforged.neoforge.event.entity.living.LivingDeathEvent;
import net.neoforged.neoforge.event.entity.living.LivingIncomingDamageEvent;
import net.neoforged.neoforge.event.entity.player.PlayerEvent;
import net.neoforged.neoforge.event.tick.ServerTickEvent;
import org.joml.Vector3d;
import org.slf4j.Logger;

import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.Deque;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;

/**
 * Test only: keeps the LLM test agents from drowning or being crushed while they play, and records every intervention
 * as a PPRESCUE line in the server log (see {@link RescueLog}).
 * <p>
 * It does nothing unless the server JVM runs with {@code -Dpackpack.agentRescue=true}, which the e2e harness sets and
 * the shipped pack never does, and then only for players carrying the scoreboard tag {@code packpack_agent}. In
 * {@code act} mode a trigger ({@link RescueRules}) runs a ladder: say so, give breath back, take the player to a safe
 * anchor. In {@code observe_only} mode it only records the triggers, which is how the real danger is measured. The
 * commands are "/packpack agent ..." at op level 4, for the harness's RCON and never the agent.
 * <p>
 * The anchor is kept in the frame of the ship: the ship and the cell in it where a tagged player last stood in a sealed
 * dry cell, resolved through Sable to world space only when a rescue needs it, since the ship may have moved, launched
 * or turned by then.
 */
@EventBusSubscriber(modid = PackPackTweaks.MOD_ID)
public final class AgentRescue {
    public static final String PROPERTY = RescueSwitch.PROPERTY;
    public static final String TAG = RescueSwitch.TAG;

    private static final Logger LOGGER = LogUtils.getLogger();
    private static final boolean ENABLED = RescueSwitch.enabled();
    private static final long NEVER = RescueTracker.NEVER;
    private static final int REMEMBER_EVERY_TICKS = 10;
    private static final int MAX_LEASE_TICKS = 72_000;
    private static final int CANDIDATES_TRIED = 8;
    private static final double EYE_HEIGHT = 1.62;

    static final ResourceLocation[] SUIT = {
            ResourceLocation.parse("create:copper_diving_helmet"), ResourceLocation.parse("create_submarine:diving_chestplate"),
            ResourceLocation.parse("create_submarine:diving_leggings"), ResourceLocation.parse("create:copper_diving_boots"),
    };
    static final EquipmentSlot[] SUIT_SLOTS = {EquipmentSlot.HEAD, EquipmentSlot.CHEST, EquipmentSlot.LEGS, EquipmentSlot.FEET};

    enum Mode {
        ACT("act"), OBSERVE_ONLY("observe_only");

        final String id;

        Mode(String id) {
            this.id = id;
        }
    }

    private static volatile Mode mode = Mode.ACT;
    private static final Map<UUID, Watch> WATCHES = new ConcurrentHashMap<>();

    private record Sample(long tick, Vec3 pos, double depth) {
    }

    /** Where a rescue puts the player: in the frame of a ship, or in the world for the start sub that has not launched. */
    private record Landing(Source source, ServerSubLevel ship, Vector3d local, Vec3 world) {
    }

    /** What is known about one tagged player. */
    private static final class Watch {
        final Deque<Sample> samples = new ArrayDeque<>();
        final RescueTracker tracker = new RescueTracker();
        long pressureTick = NEVER;
        long leaseFrom = NEVER;
        long leaseUntil = NEVER;
        UUID anchorShip;
        Vector3d anchorLocal;

        void sample(long tick, Vec3 pos, double depth) {
            samples.addLast(new Sample(tick, pos, depth));
            while (samples.peekFirst().tick() < tick - RescueRules.STUCK_WINDOW_TICKS - 1) {
                samples.removeFirst();
            }
        }

        /** The newest sample taken at least this long ago, or null while the history is not that long. */
        Sample before(long tick, long span) {
            Sample found = null;
            for (Sample s : samples) {
                if (s.tick() <= tick - span) {
                    found = s;
                }
            }
            return found;
        }

        double descentPerTick(long tick) {
            Sample then = before(tick, RescueRules.RATE_WINDOW_TICKS);
            return then == null ? 0 : (samples.peekLast().depth() - then.depth()) / (tick - then.tick());
        }

        double displacement(long tick) {
            Sample then = before(tick, RescueRules.STUCK_WINDOW_TICKS);
            return then == null ? Double.MAX_VALUE : samples.peekLast().pos().distanceTo(then.pos());
        }

        boolean leaseActive(long tick) {
            return tick < leaseUntil;
        }

        /** A teleport is a jump, not a movement or a descent, and what put the player in danger is behind them. */
        void startOver(long tick) {
            samples.clear();
            tracker.startOver();
            pressureTick = NEVER;
            if (leaseActive(tick)) {
                leaseFrom = tick;
            }
        }
    }

    private AgentRescue() {
    }

    static boolean enabled() {
        return ENABLED;
    }

    // ---- commands ------------------------------------------------------------------------------------------------

    @SubscribeEvent
    public static void register(RegisterCommandsEvent event) {
        if (!ENABLED) {
            return;
        }
        event.getDispatcher().register(Commands.literal("packpack").requires(source -> source.hasPermission(2))
                .then(Commands.literal("agent").requires(source -> source.hasPermission(4))
                        .then(Commands.literal("status").executes(c -> say(c, status(c.getSource().getServer().getTickCount()))))
                        .then(Commands.literal("mode")
                                .then(Commands.literal(Mode.ACT.id).executes(c -> setMode(c, Mode.ACT)))
                                .then(Commands.literal(Mode.OBSERVE_ONLY.id).executes(c -> setMode(c, Mode.OBSERVE_ONLY))))
                        .then(Commands.literal("lease")
                                .then(Commands.argument("player", EntityArgument.player())
                                        .then(Commands.argument("ticks", IntegerArgumentType.integer(1, MAX_LEASE_TICKS))
                                                .executes(AgentRescue::lease))))
                        .then(Commands.literal("reset").executes(AgentRescue::reset))
                        .then(Commands.literal("anchor")
                                .then(Commands.argument("player", EntityArgument.player()).executes(AgentRescue::anchor)))));
    }

    private static int say(CommandContext<CommandSourceStack> context, String text) {
        context.getSource().sendSuccess(() -> Component.literal(text), false);
        return 1;
    }

    private static int setMode(CommandContext<CommandSourceStack> context, Mode next) {
        mode = next;
        return say(context, "agent rescue mode " + next.id);
    }

    private static int lease(CommandContext<CommandSourceStack> context) throws CommandSyntaxException {
        ServerPlayer player = EntityArgument.getPlayer(context, "player");
        int ticks = IntegerArgumentType.getInteger(context, "ticks");
        long now = player.serverLevel().getGameTime();
        Watch watch = WATCHES.computeIfAbsent(player.getUUID(), id -> new Watch());
        watch.leaseFrom = now;
        watch.leaseUntil = now + ticks;
        return say(context, "motion lease for " + player.getGameProfile().getName() + " until tick " + watch.leaseUntil);
    }

    private static int reset(CommandContext<CommandSourceStack> context) {
        for (Watch watch : WATCHES.values()) {
            watch.tracker.reset();
        }
        return say(context, "rescue cap reset for " + WATCHES.size() + " players");
    }

    private static int anchor(CommandContext<CommandSourceStack> context) throws CommandSyntaxException {
        ServerPlayer player = EntityArgument.getPlayer(context, "player");
        Watch watch = WATCHES.computeIfAbsent(player.getUUID(), id -> new Watch());
        Landing landing = findAnchor(player.serverLevel(), player, watch);
        JsonObject json = new JsonObject();
        json.addProperty("player", player.getGameProfile().getName());
        json.addProperty("anchor", landing == null ? RescueLog.NONE : landing.source().id());
        json.addProperty("anchor_ship", landing == null || landing.ship() == null ? RescueLog.NONE : landing.ship().getUniqueId().toString());
        json.addProperty("remembered_ship", watch.anchorShip == null ? RescueLog.NONE : watch.anchorShip.toString());
        if (landing != null) {
            json.add("dest", array(landing.world().x, landing.world().y, landing.world().z));
        }
        return say(context, json.toString());
    }

    private static String status(long tick) {
        JsonObject json = new JsonObject();
        json.addProperty("enabled", ENABLED);
        json.addProperty("mode", mode.id);
        json.addProperty("fair", AgentFair.on());
        json.addProperty("max_rescues", RescueRules.MAX_RESCUES);
        JsonArray players = new JsonArray();
        WATCHES.forEach((id, watch) -> {
            JsonObject p = new JsonObject();
            p.addProperty("id", id.toString());
            p.addProperty("rescues", watch.tracker.rescues());
            JsonArray active = new JsonArray();
            watch.tracker.active().forEach(t -> active.add(t.id()));
            p.add("active", active);
            p.addProperty("lease_ticks_left", Math.max(0, watch.leaseUntil - tick));
            p.addProperty("anchor_ship", watch.anchorShip == null ? RescueLog.NONE : watch.anchorShip.toString());
            players.add(p);
        });
        json.add("players", players);
        return json.toString();
    }

    private static JsonArray array(double... values) {
        JsonArray out = new JsonArray();
        for (double v : values) {
            out.add(Math.round(v * 1000.0) / 1000.0);
        }
        return out;
    }

    // ---- what is watched -----------------------------------------------------------------------------------------

    /** The four pieces Deep Seas' diver pressure counts as the copper suit; the same ones the respawn kit hands out. */
    private static boolean wearsSuit(ServerPlayer player) {
        for (int i = 0; i < SUIT.length; i++) {
            ResourceLocation worn = BuiltInRegistries.ITEM.getKey(player.getItemBySlot(SUIT_SLOTS[i]).getItem());
            if (!worn.equals(SUIT[i])) {
                return false;
            }
        }
        return true;
    }

    private static boolean tagged(ServerPlayer player) {
        return player.getTags().contains(TAG);
    }

    /** Only damage that goes through is counted: LaunchGuard and CrewReturn cancel the hits they hold off before this one hears it. */
    @SubscribeEvent(priority = EventPriority.LOWEST)
    public static void onDamage(LivingIncomingDamageEvent event) {
        if (!ENABLED || !(event.getEntity() instanceof ServerPlayer player) || !tagged(player)) {
            return;
        }
        ResourceLocation type = event.getSource().typeHolder().unwrapKey().map(ResourceKey::location).orElse(null);
        if (type != null && LaunchGrace.isDiverPressure(type)) {
            WATCHES.computeIfAbsent(player.getUUID(), id -> new Watch()).pressureTick = player.serverLevel().getGameTime();
        }
    }

    @SubscribeEvent(priority = EventPriority.LOWEST)
    public static void onDeath(LivingDeathEvent event) {
        if (!ENABLED || !(event.getEntity() instanceof ServerPlayer player) || !tagged(player)) {
            return;
        }
        Watch watch = WATCHES.computeIfAbsent(player.getUUID(), id -> new Watch());
        Trigger cause = RescueRules.primary(watch.tracker.active());
        record(player, cause == null ? RescueLog.NONE : cause.id(), "died", null, null, event.getSource().type().msgId());
        watch.startOver(player.serverLevel().getGameTime());
    }

    /** Last on purpose: the line says where every other respawn handler left the new player, on the server. */
    @SubscribeEvent(priority = EventPriority.LOWEST)
    public static void onRespawn(PlayerEvent.PlayerRespawnEvent event) {
        if (!ENABLED || !(event.getEntity() instanceof ServerPlayer player) || !tagged(player)) {
            return;
        }
        record(player, RescueLog.NONE, "respawned", null, null, event.isEndConquered() ? "end" : "");
    }

    @SubscribeEvent
    public static void onLogout(PlayerEvent.PlayerLoggedOutEvent event) {
        WATCHES.remove(event.getEntity().getUUID());
    }

    @SubscribeEvent
    public static void onTick(ServerTickEvent.Pre event) {
        if (!ENABLED) {
            return;
        }
        for (ServerPlayer player : event.getServer().getPlayerList().getPlayers()) {
            if (tagged(player)) {
                watch(player, WATCHES.computeIfAbsent(player.getUUID(), id -> new Watch()));
            }
        }
    }

    private static void watch(ServerPlayer player, Watch watch) {
        ServerLevel level = player.serverLevel();
        long now = level.getGameTime();
        if (!player.isAlive() || player.isCreative() || player.isSpectator()) {
            watch.startOver(now);
            return;
        }
        Vec3 pos = player.position();
        boolean sealed = DeepSeas.sealedAt(level, player.getEyePosition());
        double depth = surfaceY(level) - pos.y;
        boolean submerged = eyeInWater(level, player);
        watch.sample(now, pos, depth);
        if (sealed && player.onGround() && now % REMEMBER_EVERY_TICKS == 0 && !feetInWater(level, player)) {
            remember(level, player, watch);
        }
        double falling = watch.descentPerTick(now);
        double descent = RescueRules.descentOverFloor(depth, falling, floorDepth(level, player, depth, falling));
        RescueRules.Reading reading = new RescueRules.Reading(pos.y, level.getMinBuildHeight(), depth, descent, SuitRating.metres(wearsSuit(player), player.getItemBySlot(net.minecraft.world.entity.EquipmentSlot.HEAD)),
                player.getAirSupply(), player.getHealth(), sealed, submerged, watch.pressureTick == NEVER ? Long.MAX_VALUE : now - watch.pressureTick,
                watch.leaseActive(now), now - watch.leaseFrom, watch.displacement(now));
        RescueTracker.Decision decision = watch.tracker.decide(now, reading, mode == Mode.ACT);
        for (Trigger rose : decision.rose()) {
            record(player, rose.id(), mode == Mode.ACT ? "trigger" : "observe_only", null, null, "");
        }
        if (decision.newlyCapped()) {
            record(player, RescueRules.primary(decision.active()).id(), "capped", null, null, "after " + watch.tracker.rescues() + " rescues");
        }
        if (!decision.steps().isEmpty()) {
            rescue(player, watch, decision, now);
        }
    }

    /**
     * Read from the world, not from the player's cached eye-in-fluid flag: the flag is only refreshed in the player's own tick,
     * so right after a teleport or a respawn (this runs before it) it still describes the old position.
     */
    private static boolean eyeInWater(ServerLevel level, ServerPlayer player) {
        return level.dimension() == Level.OVERWORLD
                && level.getFluidState(BlockPos.containing(player.getEyePosition())).is(FluidTags.WATER);
    }

    /** The depth of the top of the first block with a collision shape below the player, within the descent horizon. */
    private static double floorDepth(ServerLevel level, ServerPlayer player, double depth, double descentPerTick) {
        if (descentPerTick <= 0) {
            return Double.POSITIVE_INFINITY;
        }
        int reach = (int) Math.ceil(descentPerTick * RescueRules.DEPTH_HORIZON_TICKS) + 1;
        BlockPos feet = player.blockPosition();
        for (int down = 0; down <= reach; down++) {
            BlockPos at = feet.below(down);
            if (at.getY() < level.getMinBuildHeight()) {
                break;
            }
            if (!level.getBlockState(at).getCollisionShape(level, at).isEmpty()) {
                return depth + (player.getY() - (at.getY() + 1));
            }
        }
        return Double.POSITIVE_INFINITY;
    }

    private static boolean feetInWater(ServerLevel level, ServerPlayer player) {
        return level.getFluidState(player.blockPosition()).is(FluidTags.WATER);
    }

    // ---- the ladder ----------------------------------------------------------------------------------------------

    private static void rescue(ServerPlayer player, Watch watch, RescueTracker.Decision decision, long now) {
        String trigger = RescueRules.primary(decision.active()).id();
        boolean changedSomething = false;
        for (Step step : decision.steps()) {
            switch (step) {
                case WARN -> {
                    player.displayClientMessage(Component.literal(RescueRules.warning(decision.active())), true);
                    record(player, trigger, "warn", null, null, "");
                }
                case REFILL_AIR -> {
                    player.setAirSupply(player.getMaxAirSupply());
                    record(player, trigger, "refill_air", null, null, "");
                    changedSomething = true;
                }
                case RETURN -> changedSomething |= returnToAnchor(player, watch, trigger, now);
            }
        }
        watch.tracker.settle(changedSomething);
    }

    private static boolean returnToAnchor(ServerPlayer player, Watch watch, String trigger, long now) {
        ServerLevel level = player.serverLevel();
        Landing landing = findAnchor(level, player, watch);
        if (landing == null) {
            record(player, trigger, "no_safe_anchor", null, null, "");
            return false;
        }
        // The record of where they were comes before the move, and the position after it is the destination.
        record(player, trigger, "teleport", landing, landing.world(), "");
        if (player.isPassenger()) {
            player.stopRiding();
        }
        player.teleportTo(level, landing.world().x, landing.world().y, landing.world().z, Set.of(), player.getYRot(), player.getXRot());
        player.setDeltaMovement(Vec3.ZERO);
        player.resetFallDistance();
        ((EntityMovementExtension) player).sable$setTrackingSubLevel(landing.ship());
        watch.startOver(now);
        return true;
    }

    // ---- the anchor ----------------------------------------------------------------------------------------------

    private static double surfaceY(ServerLevel level) {
        Integer sea = OuterSea.level(level);
        return sea != null ? sea : HelmConstants.integer("depth", "surface_y");
    }

    private static void remember(ServerLevel level, ServerPlayer player, Watch watch) {
        ServerSubLevel ship = shipAround(level, player);
        if (ship != null) {
            watch.anchorShip = ship.getUniqueId();
            watch.anchorLocal = ship.logicalPose().transformPositionInverse(new Vector3d(player.getX(), player.getY(), player.getZ()));
        }
    }

    static ServerSubLevel shipAround(ServerLevel level, ServerPlayer player) {
        SubLevel tracking = Sable.HELPER.getTrackingSubLevel(player);
        if (tracking instanceof ServerSubLevel ship) {
            return ship;
        }
        for (ServerSubLevel ship : ShipSense.select(level, player.position(), "all")) {
            if (LaunchGuard.aboard(ship, player)) {
                return ship;
            }
        }
        return null;
    }

    /** The first anchor of {@link RescueRules#anchorOrder} that is still safe to stand in, or null. */
    private static Landing findAnchor(ServerLevel level, ServerPlayer player, Watch watch) {
        for (Source source : RescueRules.anchorOrder(LaunchedSub.locate(level).isPresent())) {
            Landing landing = switch (source) {
                case NEARBY_SHIP -> nearestSealedCell(level, player.position());
                case REMEMBERED_SHIP -> rememberedCell(level, watch);
                case START_SUB -> startSub(level);
            };
            if (landing != null) {
                return landing;
            }
        }
        return null;
    }

    private static Landing nearestSealedCell(ServerLevel level, Vec3 from) {
        List<ServerSubLevel> ships = ShipSense.select(level, from, "all").stream()
                .filter(ship -> ship.logicalPose().position().distance(from.x, from.y, from.z) <= RescueRules.NEARBY_BLOCKS)
                .limit(RescueRules.NEARBY_SHIPS).toList();
        Landing best = null;
        double bestDistance = Double.MAX_VALUE;
        for (ServerSubLevel ship : ships) {
            Landing candidate = nearestOnShip(level, ship, from);
            double distance = candidate == null ? Double.MAX_VALUE : candidate.world().distanceToSqr(from);
            if (distance < bestDistance) {
                best = candidate;
                bestDistance = distance;
            }
        }
        return best;
    }

    private static Landing nearestOnShip(ServerLevel level, ServerSubLevel ship, Vec3 from) {
        record Cell(BlockPos pos, double distance) {
        }
        List<Cell> cells = new ArrayList<>();
        for (BlockPos cell : DeepSeas.sealedCells(ship.getUniqueId())) {
            Vector3d world = ship.logicalPose().transformPosition(new Vector3d(cell.getX() + 0.5, cell.getY(), cell.getZ() + 0.5));
            cells.add(new Cell(cell, world.distanceSquared(from.x, from.y, from.z)));
        }
        cells.sort(Comparator.comparingDouble(Cell::distance));
        int tried = 0;
        for (Cell cell : cells) {
            if (!floored(level, cell.pos())) {
                continue;
            }
            Landing landing = habitable(level, ship, new Vector3d(cell.pos().getX() + 0.5, cell.pos().getY(), cell.pos().getZ() + 0.5),
                    Source.NEARBY_SHIP);
            if (landing != null || ++tried >= CANDIDATES_TRIED) {
                return landing;
            }
        }
        return null;
    }

    private static boolean floored(ServerLevel level, BlockPos feet) {
        return level.getBlockState(feet.below()).isFaceSturdy(level, feet.below(), Direction.UP);
    }

    private static Landing rememberedCell(ServerLevel level, Watch watch) {
        if (watch.anchorShip == null) {
            return null;
        }
        BlockPos feet = BlockPos.containing(watch.anchorLocal.x, watch.anchorLocal.y + 0.01, watch.anchorLocal.z);
        if (!floored(level, feet)) {
            return null;
        }
        return ShipSense.select(level, Vec3.ZERO, watch.anchorShip.toString()).stream().findFirst()
                .map(ship -> habitable(level, ship, watch.anchorLocal, Source.REMEMBERED_SHIP)).orElse(null);
    }

    /** The landing when a player standing at this ship-local spot has air to stand in and Deep Seas counts their eye as sealed, else null. */
    private static Landing habitable(ServerLevel level, ServerSubLevel ship, Vector3d local, Source source) {
        BlockPos feet = BlockPos.containing(local.x, local.y + 0.01, local.z);
        if (!level.getBlockState(feet).isAir() || !level.getBlockState(feet.above()).isAir()) {
            return null;
        }
        Vector3d eye = ship.logicalPose().transformPosition(new Vector3d(local.x, local.y + EYE_HEIGHT, local.z));
        if (!DeepSeas.sealedAt(level, new Vec3(eye.x, eye.y, eye.z))) {
            return null;
        }
        Vector3d world = ship.logicalPose().transformPosition(new Vector3d(local));
        return new Landing(source, ship, new Vector3d(local), new Vec3(world.x, world.y, world.z));
    }

    /** The spot the start sub's spawn cell is, while she has not launched and her cabin is still air. */
    private static Landing startSub(ServerLevel level) {
        BlockPos feet = StartStorage.origin(level);
        if (!level.getBlockState(feet).isAir() || !level.getBlockState(feet.above()).isAir()
                || !level.getFluidState(feet).isEmpty() || !level.getFluidState(feet.above()).isEmpty()) {
            return null;
        }
        return new Landing(Source.START_SUB, null, null, new Vec3(feet.getX() + 0.5, feet.getY(), feet.getZ() + 0.5));
    }

    // ---- the record ----------------------------------------------------------------------------------------------

    private static void record(ServerPlayer player, String trigger, String action, Landing landing, Vec3 dest, String detail) {
        ServerLevel level = player.serverLevel();
        SubLevel tracking = Sable.HELPER.getTrackingSubLevel(player);
        RescueLog.Entry entry = new RescueLog.Entry(level.getGameTime(), player.getGameProfile().getName(), mode.id, trigger, action,
                new double[]{player.getX(), player.getY(), player.getZ()}, surfaceY(level) - player.getY(), player.getAirSupply(),
                player.getHealth(), DeepSeas.sealedAt(level, player.getEyePosition()),
                player.getVehicle() == null ? null : player.getVehicle().getType().builtInRegistryHolder().key().location().toString(),
                tracking == null ? null : tracking.getUniqueId().toString(), landing == null ? null : landing.source().id(),
                landing == null || landing.ship() == null ? null : landing.ship().getUniqueId().toString(),
                dest == null ? null : new double[]{dest.x, dest.y, dest.z}, detail);
        LOGGER.info(RescueLog.line(entry));
    }
}
