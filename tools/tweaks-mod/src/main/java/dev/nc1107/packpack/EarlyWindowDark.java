package dev.nc1107.packpack;

import com.mojang.logging.LogUtils;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import net.minecraft.client.Minecraft;
import net.minecraft.client.Options;
import net.neoforged.api.distmarker.Dist;
import net.neoforged.bus.api.SubscribeEvent;
import net.neoforged.fml.common.EventBusSubscriber;
import net.neoforged.fml.event.lifecycle.FMLClientSetupEvent;
import net.neoforged.fml.loading.FMLPaths;
import org.slf4j.Logger;

/**
 * Turns "Monochrome Logo" on once per install, so the next start's first seconds are black and not Mojang red.
 *
 * <p>NeoForge's early window picks its colour before any mod loads, from that option in options.txt alone; no fml.toml
 * setting reaches it, and the pack's own options.txt only lands on new installs (packwiz preserves a player's). In this
 * pack the option changes nothing else a player can see: every loading screen after that is navy either way (see
 * SeaLoadingScreen). It is set once, and a marker file keeps a player who turns it off again from having it turned back.
 */
@EventBusSubscriber(modid = PackPackTweaks.MOD_ID, value = Dist.CLIENT)
public final class EarlyWindowDark {

    static final String MARKER = "packpack-early-window-dark.txt";

    private static final Logger LOGGER = LogUtils.getLogger();

    private EarlyWindowDark() {
    }

    @SubscribeEvent
    public static void setup(FMLClientSetupEvent event) {
        event.enqueueWork(() -> darken(Minecraft.getInstance().options, FMLPaths.CONFIGDIR.get().resolve(MARKER)));
    }

    static void darken(Options options, Path marker) {
        if (Files.exists(marker)) {
            return;
        }
        if (!options.darkMojangStudiosBackground().get()) {
            options.darkMojangStudiosBackground().set(true);
            options.save();
            LOGGER.info("Monochrome Logo is on, so NeoForge's early window starts black instead of red");
        }
        try {
            Files.writeString(marker, "The pack turned Monochrome Logo on once so the early loading window starts dark. "
                + "Delete this file to have it do that again.\n");
        } catch (IOException e) {
            LOGGER.warn("Could not write {}: {}", marker, e.toString());
        }
    }
}
