package dev.nc1107.packpack.mixin;

import dev.nc1107.packpack.ToxicTint;
import dev.nc1107.packpack.Toxicity;
import net.minecraft.client.multiplayer.ClientLevel;
import net.minecraft.world.level.Level;
import net.minecraft.world.phys.Vec3;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfoReturnable;

/** The overworld's sky takes the poisoned air's haze (ToxicTint); its fog does too, in UnderSeaFog. */
@Mixin(ClientLevel.class)
public abstract class ToxicSkyMixin {

    @Inject(method = "getSkyColor", at = @At("RETURN"), cancellable = true)
    private void packpack$toxicHaze(Vec3 position, float partialTick, CallbackInfoReturnable<Vec3> info) {
        ClientLevel level = (ClientLevel) (Object) this;
        if (level.dimension() != Level.OVERWORLD) {
            return;
        }
        Vec3 sky = info.getReturnValue();
        float[] hazed = ToxicTint.sky((float) sky.x, (float) sky.y, (float) sky.z, Toxicity.client());
        info.setReturnValue(new Vec3(hazed[0], hazed[1], hazed[2]));
    }
}
