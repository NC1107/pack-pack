package dev.nc1107.packpack;

import com.mojang.logging.LogUtils;
import java.util.HashMap;
import java.util.HashSet;
import java.util.Map;
import java.util.Optional;
import java.util.Set;
import java.util.UUID;
import net.minecraft.server.level.ServerLevel;
import net.neoforged.bus.api.SubscribeEvent;
import net.neoforged.fml.common.EventBusSubscriber;
import net.neoforged.neoforge.event.server.ServerStoppedEvent;
import net.neoforged.neoforge.event.tick.ServerTickEvent;
import org.slf4j.Logger;

/**
 * Finds out whether a launched sub that is not loaded still exists. Being unloaded only means nobody is near her, so
 * the chunks round her last seen place are held for a few ticks and Sable is given time to bring her back
 * ({@link KeelSearch}); what the search finds is remembered for a while, and until it has found anything the answer is unknown.
 * The server thread never waits: a search is asked for and read again on a later call.
 */
@EventBusSubscriber(modid = PackPackTweaks.MOD_ID)
public final class KeelWatch {
    private static final Logger LOGGER = LogUtils.getLogger();
    private static final UUID HOLDER = UUID.fromString("6c2f0f4e-7a41-4c0b-9b52-0e5d3a1f7c88");
    /** How long a ship found whole is taken to be so once she has unloaded again, before she is looked for anew. */
    private static final long FOUND_TICKS = 600;
    /** A ship found whole and then loaded by someone is seen by the sub's own checks again, and what was found of her is no longer news. */
    private static final long SEEN_TICKS = 20;

    private record Running(UUID ship, KeelSearch search) {
    }

    private static Running running;
    private static final Set<UUID> confirmedLost = new HashSet<>();
    private static final Map<UUID, Long> foundUntil = new HashMap<>();

    private KeelWatch() {
    }

    /** What is known of a launched sub that is not loaded: lost once confirmed, otherwise unknown while a search runs. */
    static Keel.Standing ask(ServerLevel level, LaunchedSub.Launched sub) {
        if (confirmedLost.contains(sub.ship())) {
            return Keel.Standing.LOST;
        }
        if (foundUntil.getOrDefault(sub.ship(), 0L) > level.getGameTime()) {
            return Keel.Standing.INTACT;
        }
        if (running == null && sub.position().isPresent()) {
            CabinHold.request(HOLDER, level, sub.position().get());
            running = new Running(sub.ship(), new KeelSearch(level.getGameTime()));
        }
        return Keel.Standing.UNKNOWN;
    }

    @SubscribeEvent
    public static void onServerTick(ServerTickEvent.Post event) {
        ServerLevel level = event.getServer().overworld();
        if (!foundUntil.isEmpty() && level.getGameTime() % SEEN_TICKS == 0) {
            LaunchedSub.locate(level).filter(LaunchedSub.Launched::live).ifPresent(sub -> foundUntil.remove(sub.ship()));
        }
        if (running == null) {
            return;
        }
        Optional<LaunchedSub.Launched> now = LaunchedSub.locate(level).filter(sub -> sub.ship().equals(running.ship()));
        if (now.isEmpty()) {
            finish();
            return;
        }
        switch (running.search().step(level.getGameTime(), now.get().live(), CabinHold.loaded(HOLDER))) {
            case SEARCHING -> {
            }
            case FOUND -> {
                if (!LostSub.hasCabin(level)) {
                    LOGGER.info("The launched sub {} is loaded but has no cabin", running.ship());
                    confirmedLost.add(running.ship());
                } else {
                    foundUntil.put(running.ship(), level.getGameTime() + FOUND_TICKS);
                }
                finish();
            }
            case GONE -> {
                LOGGER.info("The launched sub {} is not where she was last seen, with the chunks loaded", running.ship());
                confirmedLost.add(running.ship());
                finish();
            }
            case GAVE_UP -> {
                LOGGER.warn("The search for the launched sub {} found her chunks unloadable", running.ship());
                finish();
            }
        }
    }

    private static void finish() {
        CabinHold.release(HOLDER);
        running = null;
    }

    @SubscribeEvent
    public static void onServerStopped(ServerStoppedEvent event) {
        running = null;
        confirmedLost.clear();
        foundUntil.clear();
    }
}
