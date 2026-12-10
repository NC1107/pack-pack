package dev.nc1107.packpack;

import com.mojang.logging.LogUtils;
import java.lang.reflect.Field;
import net.neoforged.api.distmarker.Dist;
import net.neoforged.fml.common.Mod;
import net.neoforged.fml.earlydisplay.ColourScheme;
import org.slf4j.Logger;

/**
 * The loading screens in deep sea navy instead of Mojang red.
 *
 * <p>NeoForge's early window and the overlay it hands over to (the startup loading screen) both read their background
 * from FML's {@link ColourScheme}, which has no setting for it, only red or black by the "Monochrome Logo" option. The
 * early window is drawn before any mod is loaded, so its first seconds keep their colour; from this mod's construction
 * on, both schemes are navy. Monochrome players keep a dark screen: navy is as dark as black is for that purpose.
 * Vanilla's own overlay for later resource reloads is recoloured by {@code LoadingOverlayMixin}.
 *
 * <p>This is the mod's client entry point, so it runs as early as a mod can, and never on a dedicated server, which has
 * no early window.
 */
@Mod(value = PackPackTweaks.MOD_ID, dist = Dist.CLIENT)
public final class SeaLoadingScreen {

    public static final int RED = 0x0B;
    public static final int GREEN = 0x26;
    public static final int BLUE = 0x38;
    public static final int ARGB = 0xFF000000 | RED << 16 | GREEN << 8 | BLUE;

    private static final Logger LOGGER = LogUtils.getLogger();

    public SeaLoadingScreen() {
        paintEarlyWindow();
        EarlyWindowFish.swimIn();
    }

    private static void paintEarlyWindow() {
        try {
            Field background = ColourScheme.class.getDeclaredField("background");
            background.setAccessible(true);
            for (ColourScheme scheme : ColourScheme.values()) {
                background.set(scheme, new ColourScheme.Colour(RED, GREEN, BLUE));
            }
        } catch (ReflectiveOperationException | RuntimeException e) {
            LOGGER.warn("The loading screen keeps its own colours: {}", e.toString());
        }
    }
}
