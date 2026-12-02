package dev.nc1107.packpack;

import com.mojang.logging.LogUtils;
import dev.ryanhcode.sable.api.sublevel.ServerSubLevelContainer;
import dev.ryanhcode.sable.api.sublevel.SubLevelContainer;
import dev.ryanhcode.sable.companion.math.BoundingBox3ic;
import dev.ryanhcode.sable.sublevel.ServerSubLevel;
import net.minecraft.resources.ResourceLocation;
import org.jetbrains.annotations.Nullable;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.neoforged.bus.api.SubscribeEvent;
import net.neoforged.fml.common.EventBusSubscriber;
import net.neoforged.neoforge.event.entity.living.LivingIncomingDamageEvent;
import net.neoforged.neoforge.event.tick.ServerTickEvent;
import org.joml.Vector3d;
import org.slf4j.Logger;

import java.util.HashSet;
import java.util.Map;
import java.util.Set;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;

/**
 * Keeps the launch and the loading of the start sub from crushing the people in it (see {@link LaunchGrace} for why
 * they would be). A launch from a click arrives between two ticks, so the next thing to run is the players' tick, and a
 * scan left to a tick event would come after their first pressure check. So the launch calls {@link #shipsAppeared} right
 * after the assembly, and every tick starts by doing the same for ships that were loaded since, and for a ship with the
 * relic helm that is Deep Seas' first compartment scan, run and waited for at once. If that scan does not come back in
 * time, or the plot is not loaded yet, the grace holds off Deep Seas' diver pressure for the players aboard that ship, for
 * at most {@link LaunchGrace#MAX_AGE_TICKS} ticks and only until the ship has been scanned. A ship that is only noticed
 * when a pressure hit lands on someone in it (loaded in that very tick) is noticed then, and the hit is the first one held off.
 */
@EventBusSubscriber(modid = PackPackTweaks.MOD_ID)
public final class LaunchGuard {
    private static final Logger LOGGER = LogUtils.getLogger();
    private static final ResourceLocation RELIC_HELM = ResourceLocation.fromNamespaceAndPath(PackPackTweaks.MOD_ID, "relic_helm");
    /** The ships seen so far, for as long as they are loaded: a ship that unloads and loads again arrives again. */
    private static final Map<UUID, Arrival> ARRIVALS = new ConcurrentHashMap<>();

    private static final class Arrival {
        final ServerSubLevel ship;
        final ServerLevel level;
        final long tick;
        int attempts;
        boolean primed;
        boolean engaged;
        @Nullable Boolean relic;

        Arrival(ServerLevel level, ServerSubLevel ship) {
            this.level = level;
            this.ship = ship;
            this.tick = level.getGameTime();
        }

        long age() {
            return level.getGameTime() - tick;
        }

        boolean scanned() {
            return primed || DeepSeas.hasCompartments(ship.getUniqueId());
        }

        boolean relic() {
            if (relic == null) {
                relic = ShipParts.first(level, ship, RELIC_HELM) != null;
            }
            return relic;
        }
    }

    /** Off only for the negative control of the end to end launch check (`/packpack probe guard off`); never off in play. */
    static volatile boolean enabled = true;

    private LaunchGuard() {
    }

    static void forget() {
        ARRIVALS.clear();
    }

    /**
     * Called by the launch itself, right after the assembly: a launch from a click arrives between two ticks, so the
     * next thing to run is the players' tick, and a scan left to a tick event would come after their first pressure check.
     */
    static void shipsAppeared(ServerLevel level) {
        if (!enabled) {
            return;
        }
        sync(level);
        primeYoung(level);
    }

    /** The start of every tick, before anything in it is ticked: a ship loaded since the last one is scanned first. */
    @SubscribeEvent
    public static void onTickStart(ServerTickEvent.Pre event) {
        if (!enabled) {
            return;
        }
        for (ServerLevel level : event.getServer().getAllLevels()) {
            sync(level);
            primeYoung(level);
        }
    }

    /** Notes the ships the level has that were not there before, and forgets the ones that are gone. */
    private static void sync(ServerLevel level) {
        ServerSubLevelContainer container = SubLevelContainer.getContainer(level);
        if (container == null) {
            return;
        }
        Set<UUID> loaded = new HashSet<>();
        for (ServerSubLevel ship : container.getAllSubLevels()) {
            loaded.add(ship.getUniqueId());
            ARRIVALS.computeIfAbsent(ship.getUniqueId(), id -> new Arrival(level, ship));
        }
        ARRIVALS.entrySet().removeIf(e -> e.getValue().level == level && !loaded.contains(e.getKey()));
    }

    private static void primeYoung(ServerLevel level) {
        for (Arrival arrival : ARRIVALS.values()) {
            if (arrival.level == level && arrival.age() <= LaunchGrace.MAX_AGE_TICKS) {
                prime(arrival);
            }
        }
    }

    private static void prime(Arrival arrival) {
        boolean scanned = arrival.scanned();
        if (!LaunchGrace.shouldPrime(!scanned && arrival.relic(), scanned, arrival.age(), arrival.attempts)) {
            return;
        }
        arrival.attempts++;
        long started = System.nanoTime();
        arrival.primed = DeepSeas.prime(arrival.level, arrival.ship, LaunchGrace.PRIME_BUDGET_MS);
        long took = (System.nanoTime() - started) / 1_000_000;
        if (arrival.primed) {
            LOGGER.info("Deep Seas compartments of ship {} scanned {} ticks after it appeared, in {} ms", arrival.ship.getUniqueId(), arrival.age(), took);
        } else {
            LOGGER.warn("Deep Seas compartments of ship {} are not scanned after {} ms (try {} of {}); the people aboard are held off pressure damage until they are",
                    arrival.ship.getUniqueId(), took, arrival.attempts, LaunchGrace.MAX_PRIME_ATTEMPTS);
        }
    }

    @SubscribeEvent
    public static void onDamage(LivingIncomingDamageEvent event) {
        ResourceLocation type = event.getSource().typeHolder().unwrapKey().map(key -> key.location()).orElse(null);
        if (!enabled || type == null || !LaunchGrace.isDiverPressure(type) || !(event.getEntity() instanceof ServerPlayer player)) {
            return;
        }
        // A ship that appeared after the last tick began (loaded in this very tick) is not known yet, and its people are
        // in the window already.
        sync(player.serverLevel());
        boolean dry = DeepSeas.sealedAt(player.serverLevel(), player.getEyePosition());
        for (Arrival arrival : ARRIVALS.values()) {
            if (arrival.level != player.serverLevel()
                    || !LaunchGrace.holdsOff(type, arrival.relic(), aboard(arrival.ship, player), arrival.age(), arrival.scanned(), dry)) {
                continue;
            }
            event.setCanceled(true);
            if (!arrival.engaged) {
                arrival.engaged = true;
                LOGGER.info("Held off {} damage to {} aboard ship {}, {} ticks after it appeared, until Deep Seas has scanned it",
                        type, player.getGameProfile().getName(), arrival.ship.getUniqueId(), arrival.age());
            }
            return;
        }
    }

    /** Whether the player is inside the box of the ship's blocks, a block wider than they are, however the ship is turned. */
    private static boolean aboard(ServerSubLevel ship, ServerPlayer player) {
        Vector3d local = new Vector3d(player.getX(), player.getY(), player.getZ());
        ship.logicalPose().transformPositionInverse(local);
        BoundingBox3ic box = ship.getPlot().getBoundingBox();
        return local.x >= box.minX() - 1 && local.x <= box.maxX() + 2
                && local.y >= box.minY() - 1 && local.y <= box.maxY() + 2
                && local.z >= box.minZ() - 1 && local.z <= box.maxZ() + 2;
    }
}
