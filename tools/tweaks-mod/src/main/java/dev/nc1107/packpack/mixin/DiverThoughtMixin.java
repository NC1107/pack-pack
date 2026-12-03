package dev.nc1107.packpack.mixin;

import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Pseudo;
import org.spongepowered.asm.mixin.injection.Constant;
import org.spongepowered.asm.mixin.injection.ModifyConstant;

/**
 * Deep Seas draws a diver's pressure thought ("I can feel the water squeezing me.") and its blur 72 pixels above
 * the bottom of the screen, which is where the action bar is, so it covered the airlock's and the helm's messages
 * (a playtest could only read "The airlock ... your hand"). The pack lifts it a line clear of the action bar.
 */
@Pseudo
@Mixin(targets = "com.maxenonyme.createsubmarine.submarine.client.DiverHud", remap = false)
public abstract class DiverThoughtMixin {

    private static final int DEEP_SEAS_THOUGHT_Y = 72;
    private static final int THOUGHT_Y_ABOVE_ACTION_BAR = 96;

    @ModifyConstant(method = "onRenderGui", constant = @Constant(intValue = DEEP_SEAS_THOUGHT_Y), require = 1)
    private static int packpack$thoughtAboveActionBar(int deepSeasThoughtY) {
        return THOUGHT_Y_ABOVE_ACTION_BAR;
    }
}
