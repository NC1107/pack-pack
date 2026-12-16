package dev.nc1107.packpack;

import com.mojang.logging.LogUtils;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.server.MinecraftServer;
import net.minecraft.server.level.ServerLevel;
import net.neoforged.bus.api.SubscribeEvent;
import net.neoforged.fml.common.EventBusSubscriber;
import net.neoforged.neoforge.event.server.ServerStartedEvent;
import org.slf4j.Logger;

/**
 * Builds the start sub while the server starts, before anyone can join. A singleplayer world is joined by its own
 * player as soon as the integrated server is up, and the datapack's own build waits for the chunks and then goes
 * up a slice a tick, so a new player used to stand on the sea floor and watch the sub appear around them. Here the
 * chunks are loaded on the spot and every slice runs at once: the stall is part of the world's loading screen. The boot
 * function must not ask "if loaded" like the tick build does: that wants chunks that tick, and none but those at the
 * spawn do before the server's first tick. If the build fails, the datapack's tick build still does it, holding new
 * players blind.
 */
@EventBusSubscriber(modid = PackPackTweaks.MOD_ID)
public final class StartBuild {
    private static final Logger LOGGER = LogUtils.getLogger();
    /** The chunks the datapack's build and its forceload area (the crash site, x -47..29 and z -19..19) lie in. */
    private static final int CHUNK_MIN_X = -3;
    private static final int CHUNK_MAX_X = 2;
    private static final int CHUNK_MIN_Z = -2;
    private static final int CHUNK_MAX_Z = 2;
    private static final ResourceLocation FUNCTION = ResourceLocation.fromNamespaceAndPath("packpack", "build_start_at_boot");

    private StartBuild() {
    }

    @SubscribeEvent
    public static void onServerStarted(ServerStartedEvent event) {
        MinecraftServer server = event.getServer();
        if (built(server)) {
            return;
        }
        ServerLevel overworld = server.overworld();
        long started = System.nanoTime();
        for (int x = CHUNK_MIN_X; x <= CHUNK_MAX_X; x++) {
            for (int z = CHUNK_MIN_Z; z <= CHUNK_MAX_Z; z++) {
                overworld.getChunk(x, z);
            }
        }
        var function = server.getFunctions().get(FUNCTION);
        if (function.isEmpty()) {
            LOGGER.warn("The datapack has no {}; it builds the start sub from its tick function", FUNCTION);
            return;
        }
        server.getFunctions().execute(function.get(), server.createCommandSourceStack().withLevel(overworld).withSuppressedOutput().withPermission(4));
        long took = (System.nanoTime() - started) / 1_000_000;
        if (built(server)) {
            LOGGER.info("The start sub was built before anyone joined, in {} ms", took);
        } else {
            LOGGER.warn("The start sub was not built at boot after {} ms; the datapack builds it from its tick function", took);
        }
    }

    private static boolean built(MinecraftServer server) {
        return server.getCommandStorage().get(StartStorage.ID).contains("built");
    }
}
