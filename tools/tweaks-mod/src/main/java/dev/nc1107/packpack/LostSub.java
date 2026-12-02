package dev.nc1107.packpack;

import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Optional;
import java.util.Set;
import java.util.function.Function;
import dev.ryanhcode.sable.Sable;
import mcjty.lostcities.api.ILostCities;
import mcjty.lostcities.api.ILostCityInformation;
import mcjty.lostcities.api.ILostSphere;
import net.minecraft.commands.Commands;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.core.component.DataComponentType;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.nbt.CompoundTag;
import net.minecraft.network.chat.Component;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.tags.FluidTags;
import net.minecraft.util.RandomSource;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.phys.Vec3;
import net.neoforged.bus.api.SubscribeEvent;
import net.neoforged.fml.InterModComms;
import net.neoforged.fml.event.lifecycle.InterModEnqueueEvent;
import net.neoforged.neoforge.event.RegisterCommandsEvent;
import net.neoforged.neoforge.event.entity.player.PlayerEvent;
import net.neoforged.neoforge.event.tick.PlayerTickEvent;
import org.slf4j.Logger;
import com.mojang.logging.LogUtils;

/**
 * Players respawn at the world spawn, which is inside the start sub on the sea floor. If the sub
 * has been flooded or taken apart, or has launched and left, that spot is under 200 metres of water and the
 * player would die again at once, forever. After a launch the message says so and gives the distance and bearing
 * to the sub ({@link LaunchedSub}). Until they have reached a dome they wake up in the escape pod beside the
 * sub instead, so wrecking it isn't a free trip to the domes; after that, or if the pod is flooded
 * too, somewhere random in one of the nearest few domes, which becomes their spawn. Either way
 * with a diving suit and a full backtank.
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
            "create_submarine:diving_leggings", "create:copper_diving_boots", "create:copper_backtank",
    };
    private static final ResourceLocation BACKTANK_AIR = ResourceLocation.parse("create:banktank_air");
    private static final int FULL_BACKTANK = 900;

    private static final Logger LOGGER = LogUtils.getLogger();

    private static volatile ILostCities lostCities;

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
                .then(Commands.literal("arrive").executes(context -> arrive(context.getSource().getPlayerOrException()))));
    }

    /**
     * A player who joins for the first time after the sub has launched: the start's spot is open water, so they
     * come to in the escape pod with the kit instead, and are told so. Run by the world datapack's place_new_player
     * once the launch is on record; the dome is the way out when the pod is flooded too.
     */
    static int arrive(ServerPlayer player) {
        ServerLevel level = player.serverLevel();
        if (OuterSea.level(level) == null) {
            return 0;
        }
        Optional<LaunchedSub.Launched> launched = LaunchedSub.locate(level);
        BlockPos pod = StartStorage.origin(level).offset(StartStorage.current(level.getServer()).pod());
        if (isDry(level, pod)) {
            LOGGER.info("{} joined after the launch: placed in the escape pod at {}", player.getName().getString(), pod);
            player.teleportTo(level, pod.getX() + 0.5, pod.getY(), pod.getZ() + 0.5, Set.of(), player.getYRot(), 0);
            giveKit(player);
            player.sendSystemMessage(Component.literal(RespawnText.arrival(launched, pod.getX() + 0.5, pod.getZ() + 0.5)));
            return 1;
        }
        BlockPos spot = domeSpot(level, player.getRandom());
        if (spot == null) {
            LOGGER.warn("{} joined after the launch and neither the pod nor a dome could take them", player.getName().getString());
            return 0;
        }
        LOGGER.info("{} joined after the launch with the pod flooded: moved to a dome at {}", player.getName().getString(), spot);
        player.teleportTo(level, spot.getX() + 0.5, spot.getY(), spot.getZ() + 0.5, Set.of(), player.getYRot(), 0);
        giveKit(player);
        player.sendSystemMessage(Component.literal(RespawnText.dome(false, launched, spot.getX() + 0.5, spot.getZ() + 0.5)));
        return 1;
    }

    @SubscribeEvent
    public static void onRespawn(PlayerEvent.PlayerRespawnEvent event) {
        if (event.isEndConquered() || !(event.getEntity() instanceof ServerPlayer player)) {
            return;
        }
        ServerLevel level = player.serverLevel();
        if (OuterSea.level(level) == null
                || !level.getFluidState(BlockPos.containing(player.getEyePosition())).is(FluidTags.WATER)) {
            return;
        }
        boolean ownSpawn = hasOwnSpawn(player);
        Optional<LaunchedSub.Launched> launched = LaunchedSub.locate(level);
        BlockPos pod = StartStorage.origin(level).offset(StartStorage.current(level.getServer()).pod());
        if (!player.getTags().contains(REACHED_DOME) && isDry(level, pod)) {
            LOGGER.info("{} respawned in the sea before reaching a dome: moved to the escape pod at {} ({})",
                    player.getName().getString(), pod, launched.isPresent() ? "the sub has launched" : "the sub is still here");
            player.teleportTo(level, pod.getX() + 0.5, pod.getY(), pod.getZ() + 0.5, Set.of(), player.getYRot(), 0);
            if (!ownSpawn) {
                giveKit(player);
            }
            player.sendSystemMessage(Component.literal(RespawnText.pod(ownSpawn, launched, pod.getX() + 0.5, pod.getZ() + 0.5)));
            return;
        }
        BlockPos spot = domeSpot(level, player.getRandom());
        if (spot == null) {
            LOGGER.warn("{} respawned in the sea and no dome was found to move them to (Lost Cities API {})",
                    player.getName().getString(), lostCities == null ? "missing" : "present");
            return;
        }
        LOGGER.info("{} respawned in the sea ({}): moved to a dome at {}", player.getName().getString(),
                ownSpawn ? "their bed is under water" : launched.isPresent() ? "the sub has launched" : "the start sub is gone", spot);
        player.teleportTo(level, spot.getX() + 0.5, spot.getY(), spot.getZ() + 0.5, Set.of(), player.getYRot(), 0);
        player.setRespawnPosition(level.dimension(), spot, 0, true, false);
        if (!ownSpawn) {
            giveKit(player);
        }
        player.sendSystemMessage(Component.literal(RespawnText.dome(ownSpawn, launched, spot.getX() + 0.5, spot.getZ() + 0.5)));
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

    private static boolean isDry(ServerLevel level, BlockPos feet) {
        return level.getBlockState(feet).isAir() && level.getBlockState(feet.above()).isAir();
    }

    private static void giveKit(ServerPlayer player) {
        for (String id : KIT) {
            player.getInventory().placeItemBackInInventory(kitItem(id));
        }
    }

    /**
     * Anyone who respawns under the sea is moved, or they would die there forever. The suit is
     * only for those the pack put there: the world spawn (no respawn position) and the dome
     * spot set here (forced). A bed is the player's own doing, and one left under water would
     * otherwise hand out a fresh suit on every death.
     */
    private static boolean hasOwnSpawn(ServerPlayer player) {
        return player.getRespawnPosition() != null && !player.isRespawnForced();
    }

    private static ItemStack kitItem(String id) {
        ItemStack stack = new ItemStack(BuiltInRegistries.ITEM.get(ResourceLocation.parse(id)));
        @SuppressWarnings("unchecked")
        DataComponentType<Integer> air = (DataComponentType<Integer>) BuiltInRegistries.DATA_COMPONENT_TYPE.get(BACKTANK_AIR);
        if (id.endsWith("backtank") && air != null) {
            stack.set(air, FULL_BACKTANK);
        }
        return stack;
    }

    /** A random place to stand inside one of the domes nearest the world origin. */
    private static BlockPos domeSpot(ServerLevel level, RandomSource random) {
        ILostCityInformation info = lostCities == null ? null : lostCities.getLostInfo(level);
        if (info == null) {
            return null;
        }
        List<ILostSphere> domes = nearestDomes(info);
        while (!domes.isEmpty()) {
            ILostSphere dome = domes.remove(random.nextInt(domes.size()));
            BlockPos spot = standingSpot(level, dome, random);
            if (spot != null) {
                return spot;
            }
        }
        return null;
    }

    private static List<ILostSphere> nearestDomes(ILostCityInformation info) {
        List<ILostSphere> domes = new ArrayList<>();
        Set<BlockPos> seen = new HashSet<>();
        for (int ring = 1; ring <= SEARCH_RINGS && domes.size() < DOMES_TO_PICK_FROM; ring++) {
            for (int i = -ring; i <= ring; i++) {
                for (int[] cell : new int[][]{{i, -ring}, {i, ring}, {-ring, i}, {ring, i}}) {
                    ILostSphere sphere = info.getSphere(cell[0] * SEARCH_STEP + SEARCH_OFFSET, cell[1] * SEARCH_STEP + SEARCH_OFFSET);
                    if (sphere != null && sphere.isEnabled() && sphere.getCenterPos() != null && seen.add(sphere.getCenterPos())) {
                        domes.add(sphere);
                    }
                }
            }
        }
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
