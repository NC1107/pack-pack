package dev.nc1107.packpack.mixin;

import dev.nc1107.packpack.SuitRating;
import net.neoforged.neoforge.event.tick.PlayerTickEvent;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Pseudo;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Constant;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.ModifyConstant;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

/**
 * Deep Seas lets a diver in the full Copper Diving Suit go down to 280 m, deeper than every
 * trench in this world (about 240 m), so the suit alone would reach anywhere. The pack's suit
 * holds 220 m instead ({@link SuitRating}): enough for the 200 m floor, not for the vent chambers at the bottom of the ravines, which
 * the steel-lined helmet opens at 450 m.
 */
@Pseudo
@Mixin(targets = "com.maxenonyme.createsubmarine.submarine.system.DiverPressure", remap = false)
public abstract class DiverDepthMixin {

    @Inject(method = "onPlayerTick", at = @At("HEAD"), require = 1)
    private static void packpack$whoseSuit(PlayerTickEvent.Post event, CallbackInfo ci) {
        SuitRating.measuring(event.getEntity());
    }

    @ModifyConstant(method = "onPlayerTick", constant = @Constant(doubleValue = 0.9), require = 1)
    private static double packpack$thoughtShare(double deepSeasShare) {
        return SuitRating.THOUGHT_SHARE;
    }

    @ModifyConstant(method = "onPlayerTick", constant = @Constant(intValue = 280), require = 1)
    private static int packpack$suitDepth(int deepSeasSuitDepth) {
        return SuitRating.suitLimit();
    }
}
