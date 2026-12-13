package dev.nc1107.packpack.mixin;

import dev.nc1107.packpack.SeaLoadingScreen;
import net.minecraft.client.gui.screens.LoadingOverlay;
import org.spongepowered.asm.mixin.Final;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Mutable;
import org.spongepowered.asm.mixin.Shadow;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

/**
 * The resource reload screen (F3+T, changing resource packs) in the same navy as the startup screen, so the pack never
 * flashes Mojang red. Both of vanilla's colours are replaced, for the reason SeaLoadingScreen gives.
 */
@Mixin(LoadingOverlay.class)
public abstract class LoadingOverlayMixin {

    @Shadow @Final @Mutable
    private static int LOGO_BACKGROUND_COLOR;

    @Shadow @Final @Mutable
    private static int LOGO_BACKGROUND_COLOR_DARK;

    @Inject(method = "<clinit>", at = @At("TAIL"))
    private static void packpack$seaNavy(CallbackInfo info) {
        LOGO_BACKGROUND_COLOR = SeaLoadingScreen.ARGB;
        LOGO_BACKGROUND_COLOR_DARK = SeaLoadingScreen.ARGB;
    }
}
