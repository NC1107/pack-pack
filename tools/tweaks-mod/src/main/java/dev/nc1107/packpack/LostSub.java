package dev.nc1107.packpack;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.HashSet;
import java.util.List;
import java.util.Comparator;
import java.util.Map;
import java.util.Optional;
import java.util.Set;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;
import java.util.function.Function;
import dev.ryanhcode.sable.Sable;
import dev.ryanhcode.sable.sublevel.ServerSubLevel;
import mcjty.lostcities.api.ILostCities;
import mcjty.lostcities.api.ILostCityInformation;
import mcjty.lostcities.api.ILostSphere;
import net.minecraft.commands.CommandSourceStack;
import net.minecraft.commands.Commands;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.core.component.DataComponentType;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.nbt.CompoundTag;
import net.minecraft.network.chat.Component;
import net.minecraft.resources.ResourceKey;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.tags.FluidTags;
import net.minecraft.util.RandomSource;
import net.minecraft.world.entity.EquipmentSlot;
import net.minecraft.world.entity.Pose;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.level.Level;
import net.minecraft.world.level.portal.DimensionTransition;
import net.minecraft.world.phys.Vec3;
import net.neoforged.bus.api.EventPriority;
import net.neoforged.bus.api.SubscribeEvent;
import net.neoforged.fml.InterModComms;
import net.neoforged.fml.event.lifecycle.InterModEnqueueEvent;
import net.neoforged.neoforge.event.RegisterCommandsEvent;
import net.neoforged.neoforge.event.entity.living.LivingDeathEvent;
import net.neoforged.neoforge.event.entity.player.PlayerEvent;
import net.neoforged.neoforge.event.entity.player.PlayerRespawnPositionEvent;
import net.neoforged.neoforge.event.tick.PlayerTickEvent;
import org.joml.Vector3d;
import org.slf4j.Logger;
import com.mojang.logging.LogUtils;

/**
 * Players respawn at the world spawn, which is inside the start sub on the sea floor. If the sub
 * has been flooded or taken apart, or has launched and left, that spot is under 200 metres of water and the
 * player would die again at once, forever. After a launch the message says so and gives the distance and bearing
 * to the sub ({@link LaunchedSub}). A player whose sub is loaded and has a dry cabin comes to in the cabin: she holds
 * the sea back at any depth she is rated for, which a dome does not for a diver in the copper suit. If
 * not, until they have reached a dome they wake on the sea floor at the crash scar behind the start instead, wearing a
 * fresh suit with a backtank in the pack and a minute of {@link PressureMargin}, so wrecking the sub isn't
 * a free trip to the domes; after that, or if the scar has no ground to stand on, somewhere random in the dome nearest the
 * sub's last known place (or nearest where they died when there is no sub on record), for this death only, with the
 * same minute for the way out. Every time, with no limit, and always a diving suit and a half-full backtank: a one-time kit
 * would leave a world with no way back.
 */
public final class LostSub {

    /**
     * Lost Cities can put a sphere in the middle of every 16 by 16 chunk cell (128 + 256k blocks),
     * and only answers for points inside a sphere, so those centres are what to ask about.
     */
    private static final int SEARCH_STEP = 256;
    private static final int SEARCH_OFFSET = 128;
    private static final int SEARCH_RINGS = 24;
    private static final int DOMES_TO_PICK_FROM = 4;
    static final String REACHED_DOME = "packpack_reached_dome";
    /** Set once a player has reached a dome by ship, which is the voyage. */
    static final String VOYAGED = "packpack_voyaged";
    private static final int DOME_CHECK_TICKS = 100;
    /** How often a player who has not voyaged is checked for being aboard near a dome: a ship covers the margin in seconds. */
    private static final int SHIP_CHECK_TICKS = 20;

    private static final String[] KIT = {
            "create:copper_diving_helmet", "create_submarine:diving_chestplate",
            "create_submarine:diving_leggings", "create:copper_diving_boots", "packpack_tweaks:harpoon_gun", "create:wrench",
            "create:copper_backtank",
    };
    private static final ResourceLocation BACKTANK_AIR = ResourceLocation.parse("create:banktank_air");
    private static final int KIT_BACKTANK_AIR = WorldLayers.BACKTANK_HALF_AIR;
    private static final EquipmentSlot[] WORN = {EquipmentSlot.HEAD, EquipmentSlot.CHEST, EquipmentSlot.LEGS, EquipmentSlot.FEET};
    private static final int WAKE_SEARCH_UP = 3;
    private static final int WAKE_SEARCH_DOWN = 6;

    private static final Logger LOGGER = LogUtils.getLogger();

    private static volatile ILostCities lostCities;

    /** What the respawn position event decided for a player, until their respawn event carries it out. */
    private record Decision(RespawnPlan.Choice choice, ResourceKey<Level> level, BlockPos spot, Vec3 landing, boolean ownSpawn,
                            Optional<LaunchedSub.Launched> launched) {
    }

    /** Where in a loaded ship a respawning player is put: the cabin floor next to her helm. */
    private record Cabin(Vec3 spot) {
    }

    private static final int CABIN_REACH = 4;

    /** Stands in for a dying player when the e2e harness takes and gives back the hold on the sub. */
    static final UUID PROBE_HOLDER = new UUID(0, 0);

    /** Set by the e2e harness's probe command only: the launched sub is taken to have no room for a respawning player. */
    static volatile boolean cabinClosedForTest;

    private static final Map<UUID, Decision> DECIDED = new ConcurrentHashMap<>();

    private LostSub() {
    }

    static void requestLostCities(InterModEnqueueEvent event) {
        InterModComms.sendTo(ILostCities.LOSTCITIES, ILostCities.GET_LOST_CITIES,
                () -> (Function<ILostCities, Void>) api -> {
                    lostCities = api;
                    return null;
                });
    }

    @SubscribeEvent
    public static void registerCommands(RegisterCommandsEvent event) {
        event.getDispatcher().register(Commands.literal("packpack").requires(source -> source.hasPermission(2))
                .then(Commands.literal("arrive").executes(context -> arrive(context.getSource().getPlayerOrException())))
                .then(Commands.literal("cabin").executes(context -> reportCabin(context.getSource())))
                .then(Commands.literal("wake").executes(context -> reportWake(context.getSource())))
                .then(Commands.literal("decide")
                        .then(Commands.literal("sea").executes(context -> reportDecision(context.getSource(), true, false)))
                        .then(Commands.literal("forced_dome").executes(context -> reportDecision(context.getSource(), false, true))))
                .then(Commands.literal("kit").executes(context -> {
                    giveKit(context.getSource().getPlayerOrException());
                    return 1;
                })));
    }

    /** Where a respawn would put a player in the launched sub's cabin now, for the end to end run: "cabin x y z". */
    private static int reportCabin(CommandSourceStack source) {
        Optional<Cabin> cabin = cabin(source.getLevel(), LaunchedSub.locate(source.getLevel()));
        if (cabin.isEmpty()) {
            source.sendFailure(Component.literal("no cabin"));
            return 0;
        }
        Vec3 spot = cabin.get().spot();
        source.sendSuccess(() -> Component.literal(String.format("cabin %.3f %.3f %.3f", spot.x, spot.y, spot.z)), false);
        return 1;
    }

    /**
     * What a death would decide now for a player with the given facts, for the end to end run, which cannot hold a real player:
     * "decide CHOICE", for a player who has reached a dome. "sea" is a player respawning at the world spawn in open water, "forced_dome" one whose respawn is a dry
     * dome spot an older version forced.
     */
    private static int reportDecision(CommandSourceStack source, boolean wet, boolean forcedDomeSpot) {
        ServerLevel level = source.getLevel();
        Optional<Cabin> cabin = cabin(level, LaunchedSub.locate(level));
        RespawnPlan.Choice choice = RespawnPlan.choose(false, wet, forcedDomeSpot, cabin.isPresent(), true, wakeSpot(level).isPresent());
        source.sendSuccess(() -> Component.literal("decide " + choice), false);
        return 1;
    }

    /** Where a death with no sub to take the player in would put them on the sea floor now, for the end to end run: "wake x y z". */
    private static int reportWake(CommandSourceStack source) {
        Optional<BlockPos> wake = wakeSpot(source.getLevel());
        if (wake.isEmpty()) {
            source.sendFailure(Component.literal("no wake"));
            return 0;
        }
        BlockPos at = wake.get();
        source.sendSuccess(() -> Component.literal(String.format("wake %d %d %d", at.getX(), at.getY(), at.getZ())), false);
        return 1;
    }

    /**
     * Their own suit and a half-full backtank for each new player, from the world datapack's place_new_player, which runs once
     * per player (the {@link NewWorldGrace#PLACED_TAG} it sets is what keeps the kit from being handed out twice).
     */
    static void giveKit(ServerPlayer player) {
        for (String id : KIT) {
            player.getInventory().placeItemBackInInventory(kitItem(id));
        }
    }

    /** The kit for a player put on the sea floor: the four suit pieces are worn where the slot is free, the rest is in the pack. */
    static void giveWornKit(ServerPlayer player) {
        for (String id : KIT) {
            ItemStack item = kitItem(id);
            EquipmentSlot slot = player.getEquipmentSlotForItem(item);
            if (!id.endsWith("backtank") && Arrays.asList(WORN).contains(slot) && player.getItemBySlot(slot).isEmpty()) {
                player.setItemSlot(slot, item);
            } else {
                player.getInventory().placeItemBackInInventory(item);
            }
        }
    }

    /**
     * A player who joins for the first time after the sub has launched did not take the relic's story with them, so they
     * get the keycard and the bearing to the first dome with their kit: the airlock lets nobody in from outside without a
     * card, and the computer that prints one is in a sub they may never reach. They come to in the cabin when the sub is
     * loaded and dry; otherwise on the sea floor at the crash scar, told so, and in a dome when the scar has no ground.
     * Run by the world datapack's place_new_player once the launch is on record.
     */
    static int arrive(ServerPlayer player) {
        ServerLevel level = player.serverLevel();
        if (OuterSea.level(level) == null) {
            return 0;
        }
        Optional<LaunchedSub.Launched> launched = LaunchedSub.locate(level);
        Optional<Cabin> cabin = cabinHolding(player.getUUID(), level);
        try {
            if (cabin.isPresent()) {
                Vec3 spot = cabin.get().spot();
                LOGGER.info("{} joined after the launch: placed in the cabin of the launched sub at {}", player.getName().getString(), spot);
                player.teleportTo(level, spot.x, spot.y, spot.z, Set.of(), player.getYRot(), 0);
                giveKit(player);
                giveKeycard(player);
                player.sendSystemMessage(Component.literal(RespawnText.arrivalInCabin()));
                return 1;
            }
        } finally {
            CabinHold.release(player.getUUID());
        }
        Optional<BlockPos> wake = wakeSpot(level);
        if (wake.isPresent()) {
            BlockPos at = wake.get();
            LOGGER.info("{} joined after the launch with the sub not loaded and dry: placed on the sea floor at the crash scar {}",
                    player.getName().getString(), at);
            player.teleportTo(level, at.getX() + 0.5, at.getY(), at.getZ() + 0.5, Set.of(), player.getYRot(), 0);
            giveWornKit(player);
            giveKeycard(player);
            PressureMargin.grant(player);
            player.sendSystemMessage(Component.literal(RespawnText.arrival(launched, at.getX() + 0.5, at.getZ() + 0.5)));
            return 1;
        }
        BlockPos spot = domeSpot(level, player.getRandom(), launchedAt(launched).orElse(Vec3.ZERO));
        if (spot == null) {
            LOGGER.warn("{} joined after the launch and neither the crash scar nor a dome could take them", player.getName().getString());
            return 0;
        }
        LOGGER.info("{} joined after the launch with no ground at the crash scar: moved to a dome at {}", player.getName().getString(), spot);
        player.teleportTo(level, spot.getX() + 0.5, spot.getY(), spot.getZ() + 0.5, Set.of(), player.getYRot(), 0);
        giveKit(player);
        giveKeycard(player);
        PressureMargin.grant(player);
        player.sendSystemMessage(Component.literal(RespawnText.dome(false, launched, spot.getX() + 0.5, spot.getZ() + 0.5) + RespawnText.KEYCARD));
        return 1;
    }

    private static void giveKeycard(ServerPlayer player) {
        RelicSystems.RelicComputer.giveKeycardAndBearing(player);
        player.addTag(RelicSystems.PRINTED_KEYCARD);
    }

    /**
     * Decides where the player respawns, before the new player exists. The respawn event is too late to move them:
     * it fires while the connection still belongs to the dead player, so a teleport there moves the corpse, and the new
     * player stays at the world spawn, in the sea, until their client acknowledges the position packet.
     */
    @SubscribeEvent(priority = EventPriority.LOW)
    public static void chooseRespawn(PlayerRespawnPositionEvent event) {
        if (!(event.getEntity() instanceof ServerPlayer old)) {
            return;
        }
        DECIDED.remove(old.getUUID());
        DimensionTransition transition = event.getDimensionTransition();
        ServerLevel level = transition.newLevel();
        Vec3 at = transition.pos();
        if (OuterSea.level(level) == null) {
            return;
        }
        BlockPos eyes = BlockPos.containing(at.x, at.y + old.getEyeHeight(Pose.STANDING), at.z);
        Optional<BlockPos> wake = wakeSpot(level);
        boolean wet = !event.isFromEndFight() && level.getFluidState(eyes).is(FluidTags.WATER);
        boolean forcedDomeSpot = old.getRespawnPosition() != null && old.isRespawnForced();
        Optional<Cabin> cabin = wet || forcedDomeSpot ? cabinHolding(old.getUUID(), level) : Optional.empty();
        Optional<LaunchedSub.Launched> launched = LaunchedSub.locate(level);
        RespawnPlan.Choice choice = RespawnPlan.choose(event.isFromEndFight(), wet, forcedDomeSpot, cabin.isPresent(),
                old.getTags().contains(REACHED_DOME), wake.isPresent());
        if (choice != RespawnPlan.Choice.SUB) {
            CabinHold.release(old.getUUID());
        }
        if (choice == RespawnPlan.Choice.STAY) {
            return;
        }
        boolean ownSpawn = RespawnPlan.ownSpawn(old.getRespawnPosition() != null, old.isRespawnForced(), transition.missingRespawnBlock());
        String name = old.getName().getString();
        BlockPos spot = wake.orElse(BlockPos.ZERO);
        Vec3 landing = Vec3.atBottomCenterOf(spot);
        if (choice == RespawnPlan.Choice.SUB) {
            landing = cabin.get().spot();
            spot = BlockPos.containing(landing);
            LOGGER.info("{} respawned in the sea: moved into the cabin of the launched sub at {}", name, landing);
        } else if (choice == RespawnPlan.Choice.WAKE) {
            LOGGER.info("{} respawned in the sea before reaching a dome: moved to the sea floor at the crash scar {} ({})", name, spot,
                    launched.isPresent() ? "the sub has launched" : "the sub is still here");
        } else {
            spot = domeSpot(level, old.getRandom(), launchedAt(launched).orElse(at));
            if (spot == null) {
                LOGGER.warn("{} respawned in the sea and no dome was found to move them to (Lost Cities API {})", name,
                        lostCities == null ? "missing" : "present");
                return;
            }
            LOGGER.info("{} respawned in the sea ({}): moved to a dome at {}", name,
                    ownSpawn ? "their bed is under water" : launched.isPresent() ? "the sub cannot take them in" : "the start sub is gone", spot);
            landing = Vec3.atBottomCenterOf(spot);
        }
        event.setDimensionTransition(new DimensionTransition(level, landing, transition.speed(), transition.yRot(), transition.xRot(),
                transition.missingRespawnBlock(), transition.postDimensionTransition()));
        DECIDED.put(old.getUUID(), new Decision(choice, level.dimension(), spot, landing, ownSpawn, launched));
    }

    /**
     * The new player exists now: gives them what the decision promised, and puts them where it said if another mod moved
     * the respawn after it. The kit goes only to those the pack put there: the world spawn (no respawn position) and the dome
     * spot an older version forced. A bed is the player's own doing, and one left under water would otherwise hand out a fresh suit
     * on every death.
     */
    @SubscribeEvent
    public static void onRespawn(PlayerEvent.PlayerRespawnEvent event) {
        if (!(event.getEntity() instanceof ServerPlayer player)) {
            return;
        }
        Decision decision = DECIDED.remove(player.getUUID());
        if (decision == null) {
            return;
        }
        try {
            carryOut(player, decision);
        } finally {
            CabinHold.release(player.getUUID());
        }
    }

    private static void carryOut(ServerPlayer player, Decision decision) {
        ServerLevel level = player.getServer().getLevel(decision.level());
        Vec3 now = player.position();
        Vec3 landing = decision.choice() == RespawnPlan.Choice.SUB
                ? cabin(level, LaunchedSub.locate(level)).map(Cabin::spot).orElse(decision.landing()) : decision.landing();
        if (!RespawnPlan.landedAt(player.serverLevel() == level, new double[]{landing.x, landing.y, landing.z}, new double[]{now.x, now.y, now.z})) {
            LOGGER.warn("{} was decided to wake at {} but is at {} in {}: another mod moved the respawn, moving them there instead",
                    player.getName().getString(), landing, now, player.serverLevel().dimension().location());
            player.teleportTo(level, landing.x, landing.y, landing.z, Set.of(), player.getYRot(), 0);
        }
        BlockPos spot = decision.spot();
        if (decision.choice() == RespawnPlan.Choice.SUB && player.isRespawnForced()) {
            player.setRespawnPosition(level.dimension(), null, 0, false, false);
        }
        if (decision.choice() != RespawnPlan.Choice.SUB) {
            PressureMargin.grant(player);
        }
        if (!decision.ownSpawn()) {
            if (decision.choice() == RespawnPlan.Choice.WAKE) {
                giveWornKit(player);
            } else {
                giveKit(player);
            }
        }
        double x = spot.getX() + 0.5;
        double z = spot.getZ() + 0.5;
        String text = switch (decision.choice()) {
            case SUB -> RespawnText.sub(decision.ownSpawn());
            case WAKE -> {
                BlockPos origin = StartStorage.origin(level);
                yield RespawnText.wake(decision.ownSpawn(), decision.launched(), x, z, origin.getX() + 0.5, origin.getZ() + 0.5);
            }
            default -> RespawnText.dome(decision.ownSpawn(), decision.launched(), x, z);
        };
        player.sendSystemMessage(Component.literal(text));
    }

    @SubscribeEvent
    public static void onLogout(PlayerEvent.PlayerLoggedOutEvent event) {
        DECIDED.remove(event.getEntity().getUUID());
        CabinHold.release(event.getEntity().getUUID());
    }

    /**
     * Marks players once they've been inside a dome, after which a lost sub sends them to the domes, and awards the
     * voyage to one who gets there by ship. The dome's glass keeps ships out, so a player is never aboard and inside
     * at once: being aboard within reach of a dome is remembered ({@link VoyageRule}), and the voyage is awarded when
     * they are inside it soon after. A player aboard stands in the ship's plot as far as the world is concerned, so
     * the dome is looked up where the ship really is.
     */
    @SubscribeEvent
    public static void onPlayerTick(PlayerTickEvent.Post event) {
        if (!(event.getEntity() instanceof ServerPlayer player) || player.tickCount % SHIP_CHECK_TICKS != 0) {
            return;
        }
        boolean needDome = !player.getTags().contains(REACHED_DOME);
        boolean needVoyage = !player.getTags().contains(VOYAGED);
        if (!needDome && !needVoyage || !needVoyage && player.tickCount % DOME_CHECK_TICKS != 0) {
            return;
        }
        ILostCityInformation info = lostCities == null ? null : lostCities.getLostInfo(player.serverLevel());
        if (info == null) {
            return;
        }
        Vec3 where = Sable.HELPER.projectOutOfSubLevel(player.level(), player.position());
        BlockPos here = BlockPos.containing(where);
        long now = player.level().getGameTime();
        CompoundTag persisted = PlayerPersisted.of(player);
        boolean aboard = needVoyage && Sable.HELPER.getTrackingOrVehicleSubLevel(player) != null;
        if (aboard && domeWithinReach(info, where) != null) {
            VoyageRule.rememberAboardNear(persisted, now);
        }
        ILostSphere sphere = info.getSphere(here.getX(), here.getZ());
        if (sphere != null && sphere.isEnabled() && sphere.getCenterPos() != null
                && sphere.getCenterPos().distSqr(here) < sphere.getRadius() * sphere.getRadius()) {
            if (needDome) {
                player.addTag(REACHED_DOME);
                Chapter1.award(player, Chapter1.DOME);
                LOGGER.info("{} reached a dome at {}", player.getName().getString(), sphere.getCenterPos());
            }
            if (needVoyage && VoyageRule.recentlyAboardNear(persisted, now)) {
                player.addTag(VOYAGED);
                VoyageRule.forget(persisted);
                Chapter1.award(player, Chapter1.VOYAGE);
                LOGGER.info("{} reached a dome by ship at {}", player.getName().getString(), sphere.getCenterPos());
            }
        }
    }

    /**
     * The dome a point is within reach of the glass of, if any. Lost Cities only answers for points inside a sphere,
     * so it is asked about the middles of the four grid cells around the point, like the search for a dome to respawn in.
     */
    private static ILostSphere domeWithinReach(ILostCityInformation info, Vec3 point) {
        int firstX = Math.floorDiv((int) point.x - SEARCH_OFFSET, SEARCH_STEP);
        int firstZ = Math.floorDiv((int) point.z - SEARCH_OFFSET, SEARCH_STEP);
        for (int cellX = firstX; cellX <= firstX + 1; cellX++) {
            for (int cellZ = firstZ; cellZ <= firstZ + 1; cellZ++) {
                ILostSphere sphere = info.getSphere(cellX * SEARCH_STEP + SEARCH_OFFSET, cellZ * SEARCH_STEP + SEARCH_OFFSET);
                if (sphere != null && sphere.isEnabled() && sphere.getCenterPos() != null
                        && VoyageRule.withinReach(sphere.getCenterPos().distToCenterSqr(point), sphere.getRadius())) {
                    return sphere;
                }
            }
        }
        return null;
    }

    /** Ground to stand on at the crash scar behind the start sub: sturdy below, nothing solid or molten in the two cells above. */
    static Optional<BlockPos> wakeSpot(ServerLevel level) {
        BlockPos scar = StartStorage.origin(level).offset(StartStorage.current(level.getServer()).wake());
        for (int dy = WAKE_SEARCH_UP; dy >= -WAKE_SEARCH_DOWN; dy--) {
            BlockPos feet = scar.above(dy);
            BlockPos ground = feet.below();
            if (level.getBlockState(ground).isFaceSturdy(level, ground, Direction.UP) && hasRoom(level, feet) && hasRoom(level, feet.above())) {
                return Optional.of(feet);
            }
        }
        return Optional.empty();
    }

    private static boolean hasRoom(ServerLevel level, BlockPos pos) {
        return level.getBlockState(pos).getCollisionShape(level, pos).isEmpty() && !level.getFluidState(pos).is(FluidTags.LAVA);
    }

    private static boolean isDry(ServerLevel level, BlockPos feet) {
        return level.getBlockState(feet).isAir() && level.getBlockState(feet.above()).isAir();
    }

    private static ItemStack kitItem(String id) {
        ItemStack stack = new ItemStack(BuiltInRegistries.ITEM.get(ResourceLocation.parse(id)));
        @SuppressWarnings("unchecked")
        DataComponentType<Integer> air = (DataComponentType<Integer>) BuiltInRegistries.DATA_COMPONENT_TYPE.get(BACKTANK_AIR);
        if (id.endsWith("backtank") && air != null) {
            stack.set(air, KIT_BACKTANK_AIR);
        }
        return stack;
    }

    /** Where the launched ship was last known to be, if anywhere. */
    private static Optional<Vec3> launchedAt(Optional<LaunchedSub.Launched> launched) {
        return launched.flatMap(LaunchedSub.Launched::position);
    }

    /**
     * The cabin of the launched sub for a player who is about to respawn: a sub that is not loaded, because nobody is near
     * her, is loaded and held until the respawn is carried out. Only a sub that has gone missing or is flooded is no cabin.
     */
    private static Optional<Cabin> cabinHolding(UUID player, ServerLevel level) {
        holdSub(player, level);
        return cabin(level, LaunchedSub.locate(level));
    }

    /** Loads the launched sub and keeps her loaded for a player, if she exists and nobody is near enough to hold her. */
    static void holdSub(UUID player, ServerLevel level) {
        Optional<LaunchedSub.Launched> launched = LaunchedSub.locate(level);
        if (launched.isPresent() && !launched.get().live() && !cabinClosedForTest) {
            launched.flatMap(LaunchedSub.Launched::position).ifPresent(at -> CabinHold.take(player, level, at));
        }
    }

    /**
     * The respawn comes a second or more after the death, and Sable brings a ship back only a tick after her chunks are
     * up, so the sub is asked for at the death and is there when the player chooses to respawn.
     */
    @SubscribeEvent
    public static void onDeath(LivingDeathEvent event) {
        if (event.getEntity() instanceof ServerPlayer player && OuterSea.level(player.serverLevel()) != null) {
            holdSub(player.getUUID(), player.serverLevel());
        }
    }

    /** Whether the launched sub is loaded and has dry standing room by her helm: one that has not is one nobody can board. */
    static boolean hasCabin(ServerLevel level) {
        return cabin(level, LaunchedSub.locate(level)).isPresent();
    }

    /** The cabin of the launched ship if she is loaded and has dry standing room by her helm. */
    private static Optional<Cabin> cabin(ServerLevel level, Optional<LaunchedSub.Launched> launched) {
        if (launched.isEmpty() || !launched.get().live() || cabinClosedForTest) {
            return Optional.empty();
        }
        return ShipSense.select(level, Vec3.ZERO, launched.get().ship().toString()).stream().findFirst()
                .flatMap(ship -> cabinSpot(level, ship)).map(Cabin::new);
    }

    private static Optional<Vec3> cabinSpot(ServerLevel level, ServerSubLevel ship) {
        BlockPos helm = ShipSense.helmPos(level, ship);
        if (helm == null) {
            return Optional.empty();
        }
        BlockPos best = null;
        for (int dx = -CABIN_REACH; dx <= CABIN_REACH; dx++) {
            for (int dy = -2; dy <= 1; dy++) {
                for (int dz = -CABIN_REACH; dz <= CABIN_REACH; dz++) {
                    BlockPos feet = helm.offset(dx, dy, dz);
                    if (isDry(level, feet) && level.getBlockState(feet.below()).isFaceSturdy(level, feet.below(), Direction.UP)
                            && (best == null || feet.distSqr(helm) < best.distSqr(helm))) {
                        best = feet;
                    }
                }
            }
        }
        if (best == null) {
            return Optional.empty();
        }
        Vector3d world = ship.logicalPose().transformPosition(new Vector3d(best.getX() + 0.5, best.getY(), best.getZ() + 0.5));
        return Optional.of(new Vec3(world.x, world.y, world.z));
    }

    /** A random place to stand inside the dome nearest a point, or the next nearest when that one has no room. */
    private static BlockPos domeSpot(ServerLevel level, RandomSource random, Vec3 near) {
        ILostCityInformation info = lostCities == null ? null : lostCities.getLostInfo(level);
        if (info == null) {
            return null;
        }
        for (ILostSphere dome : nearestDomes(info, near)) {
            BlockPos spot = standingSpot(level, dome, random);
            if (spot != null) {
                return spot;
            }
        }
        return null;
    }

    private static List<ILostSphere> nearestDomes(ILostCityInformation info, Vec3 near) {
        List<ILostSphere> domes = new ArrayList<>();
        Set<BlockPos> seen = new HashSet<>();
        int centreX = Math.floorDiv((int) near.x - SEARCH_OFFSET, SEARCH_STEP);
        int centreZ = Math.floorDiv((int) near.z - SEARCH_OFFSET, SEARCH_STEP);
        for (int ring = 0; ring <= SEARCH_RINGS && domes.size() < DOMES_TO_PICK_FROM; ring++) {
            for (int i = -ring; i <= ring; i++) {
                for (int[] cell : new int[][]{{i, -ring}, {i, ring}, {-ring, i}, {ring, i}}) {
                    ILostSphere sphere = info.getSphere((centreX + cell[0]) * SEARCH_STEP + SEARCH_OFFSET,
                            (centreZ + cell[1]) * SEARCH_STEP + SEARCH_OFFSET);
                    if (sphere != null && sphere.isEnabled() && sphere.getCenterPos() != null && seen.add(sphere.getCenterPos())) {
                        domes.add(sphere);
                    }
                }
            }
        }
        domes.sort(Comparator.comparingDouble(dome -> dome.getCenterPos().distToCenterSqr(near.x, near.y, near.z)));
        return domes;
    }

    /** Somewhere in the middle half of the dome with solid ground under two blocks of air. */
    private static BlockPos standingSpot(ServerLevel level, ILostSphere dome, RandomSource random) {
        BlockPos centre = dome.getCenterPos();
        float reach = dome.getRadius() * 0.5f;
        for (int attempt = 0; attempt < 32; attempt++) {
            double angle = random.nextDouble() * Math.PI * 2;
            double distance = reach * Math.sqrt(random.nextDouble());
            int x = centre.getX() + (int) Math.round(Math.cos(angle) * distance);
            int z = centre.getZ() + (int) Math.round(Math.sin(angle) * distance);
            for (int y = centre.getY() + (int) reach; y > centre.getY() - 8; y--) {
                BlockPos feet = new BlockPos(x, y, z);
                BlockPos ground = feet.below();
                if (level.getBlockState(feet).isAir() && level.getBlockState(feet.above()).isAir()
                        && level.getBlockState(ground).isFaceSturdy(level, ground, Direction.UP)) {
                    return feet;
                }
            }
        }
        return null;
    }
}
