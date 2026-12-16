package dev.nc1107.packpack;

import com.mojang.logging.LogUtils;
import net.minecraft.core.BlockPos;
import net.minecraft.server.MinecraftServer;
import net.minecraft.server.level.ServerLevel;
import net.neoforged.bus.api.EventPriority;
import net.neoforged.bus.api.SubscribeEvent;
import net.neoforged.fml.ModList;
import net.neoforged.fml.common.EventBusSubscriber;
import net.neoforged.neoforge.event.entity.player.PlayerEvent;
import net.neoforged.neoforge.event.server.ServerStartedEvent;
import org.popcraft.chunky.ChunkyProvider;
import org.popcraft.chunky.api.ChunkyAPI;
import org.slf4j.Logger;

/**
 * Generates the start, the first dome and the sea between them on a dedicated server while nobody is on, so the first
 * voyage does not wait for world generation. Chunky does the work and skips what exists already, so it is simply asked
 * again at every start and whenever the server empties: nothing has to remember how far it got. It stops while anyone is
 * on, because generation would compete with the game for the same cores. An integrated server is never empty, so a
 * singleplayer world has none of this.
 */
@EventBusSubscriber(modid = PackPackTweaks.MOD_ID)
public final class StartPregen {
    private static final Logger LOGGER = LogUtils.getLogger();
    /** Set to false by the test tools, which measure idle ticks or run a Chunky task of their own. */
    static final String PROPERTY = "packpack.pregenerate";
    private static final String CHUNKY = "chunky";

    private StartPregen() {
    }

    /** After {@link StartBuild} and {@link FirstAirlock}, which listen to the same event. */
    @SubscribeEvent(priority = EventPriority.LOWEST)
    public static void onServerStarted(ServerStartedEvent event) {
        if (runsOn(event.getServer())) {
            Task.start(event.getServer().overworld());
        }
    }

    @SubscribeEvent
    public static void onJoin(PlayerEvent.PlayerLoggedInEvent event) {
        MinecraftServer server = event.getEntity().getServer();
        if (server != null && runsOn(server)) {
            Task.stop(server.overworld());
        }
    }

    @SubscribeEvent
    public static void onLeave(PlayerEvent.PlayerLoggedOutEvent event) {
        MinecraftServer server = event.getEntity().getServer();
        // The player who leaves is still on the list while the event runs.
        if (server != null && server.isRunning() && server.getPlayerCount() <= 1 && runsOn(server)) {
            Task.start(server.overworld());
        }
    }

    private static boolean runsOn(MinecraftServer server) {
        return server.isDedicatedServer() && ModList.get().isLoaded(CHUNKY)
                && !"false".equals(System.getProperty(PROPERTY));
    }

    /** Apart from the listeners, so a server without Chunky never loads a class that needs it. */
    private static final class Task {
        /** Whether the overworld task is this class's, so a join never cancels one an operator started. Chunky's threads clear it. */
        private static volatile boolean ours;
        private static boolean listening;

        static void start(ServerLevel level) {
            BlockPos start = StartStorage.origin(level);
            var dome = FirstAirlock.locateDome(level, start.getX(), start.getZ());
            if (dome.isEmpty()) {
                return;
            }
            BlockPos centre = dome.get().centre();
            PregenArea area = PregenArea.between(start.getX(), start.getZ(), centre.getX(), centre.getZ(),
                    dome.get().distanceTo(dome.get().door().getX(), dome.get().door().getZ()));
            if (!listening) {
                listening = true;
                chunky().onGenerationComplete(done -> ours &= !done.world().equals(name(level)));
            }
            ours = chunky().startTask(name(level), "rectangle", area.centreX(), area.centreZ(), area.radiusX(), area.radiusZ(), "region");
            if (ours) {
                LOGGER.info("Generating the sea from the start to the first dome while nobody is on: {}", area);
            }
        }

        static void stop(ServerLevel level) {
            if (ours) {
                chunky().cancelTask(name(level));
                ours = false;
            }
        }

        private static ChunkyAPI chunky() {
            return ChunkyProvider.get().getApi();
        }

        private static String name(ServerLevel level) {
            return level.dimension().location().toString();
        }
    }
}
