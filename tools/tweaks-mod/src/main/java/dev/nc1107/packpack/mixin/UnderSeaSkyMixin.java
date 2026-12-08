package dev.nc1107.packpack.mixin;

import dev.nc1107.packpack.UnderSeaFog;
import net.minecraft.client.Camera;
import net.minecraft.client.renderer.LevelRenderer;
import org.joml.Matrix4f;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

/**
 * Fog does not hide the stars, the sun or the moon, so under the sea a camera in air would still see them through the
 * glass. The background is then the underwater fog colour UnderSeaFog sets, as it is for a swimmer.
 */
@Mixin(LevelRenderer.class)
public abstract class UnderSeaSkyMixin {

    @Inject(method = "renderSky", at = @At("HEAD"), cancellable = true)
    private void packpack$noSkyUnderTheSea(Matrix4f frustumMatrix, Matrix4f projectionMatrix, float partialTick,
                                           Camera camera, boolean isFoggy, Runnable skyFogSetup, CallbackInfo info) {
        if (UnderSeaFog.active(camera)) {
            info.cancel();
        }
    }
}
