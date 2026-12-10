package dev.nc1107.packpack.mixin;

import net.minecraft.world.level.levelgen.SurfaceSystem;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

/**
 * Vanilla's surface pass builds pillars of packed ice and snow in frozen oceans, up from the sea floor to its noise
 * sea level. The pack's noise sea level is -64, only there to keep water out of dome interiors, and Lost Worlds fills the
 * real sea itself, so in a dome sitting in a frozen ocean the pass filled the air with columns of packed ice standing
 * on the grass. The sea's own icebergs come from the iceberg features, which use the generator's real sea level.
 */
@Mixin(SurfaceSystem.class)
public class FrozenOceanPillarsMixin {
    @Inject(method = "frozenOceanExtension", at = @At("HEAD"), cancellable = true)
    private void packpack$noPillars(CallbackInfo ci) {
        ci.cancel();
    }
}
