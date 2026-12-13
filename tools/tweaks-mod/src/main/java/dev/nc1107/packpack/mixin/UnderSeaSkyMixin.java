package dev.nc1107.packpack.mixin;

import com.llamalad7.mixinextras.injector.wrapoperation.Operation;
import com.llamalad7.mixinextras.injector.wrapoperation.WrapOperation;
import com.mojang.blaze3d.vertex.PoseStack;
import dev.nc1107.packpack.UnderSeaFog;
import dev.nc1107.packpack.UnderSeaSky;
import net.minecraft.client.Camera;
import net.minecraft.client.Minecraft;
import net.minecraft.client.renderer.LevelRenderer;
import org.joml.Matrix4f;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;

/**
 * Fog does not hide the stars, the sun, the moon or the clouds, so under the sea they would show through the glass
 * and through the water. The sky is the light from above instead (UnderSeaSky).
 *
 * <p>Both are skipped where renderLevel calls them rather than inside them, because Sodium replaces renderClouds with
 * its own cloud renderer and cancels renderSky for a camera in water before any other mod's hook there can run.
 */
@Mixin(LevelRenderer.class)
public abstract class UnderSeaSkyMixin {

    @WrapOperation(method = "renderLevel", at = @At(value = "INVOKE",
        target = "Lnet/minecraft/client/renderer/LevelRenderer;renderSky(Lorg/joml/Matrix4f;Lorg/joml/Matrix4f;FLnet/minecraft/client/Camera;ZLjava/lang/Runnable;)V"))
    private void packpack$lightFromAboveUnderTheSea(LevelRenderer renderer, Matrix4f frustumMatrix,
                                                    Matrix4f projectionMatrix, float partialTick, Camera camera,
                                                    boolean isFoggy, Runnable skyFogSetup, Operation<Void> original) {
        if (UnderSeaFog.underTheSea(camera)) {
            UnderSeaSky.render(frustumMatrix, partialTick);
        } else {
            original.call(renderer, frustumMatrix, projectionMatrix, partialTick, camera, isFoggy, skyFogSetup);
        }
    }

    @WrapOperation(method = "renderLevel", at = @At(value = "INVOKE",
        target = "Lnet/minecraft/client/renderer/LevelRenderer;renderClouds(Lcom/mojang/blaze3d/vertex/PoseStack;Lorg/joml/Matrix4f;Lorg/joml/Matrix4f;FDDD)V"))
    private void packpack$noCloudsUnderTheSea(LevelRenderer renderer, PoseStack poseStack, Matrix4f frustumMatrix,
                                              Matrix4f projectionMatrix, float partialTick, double cameraX,
                                              double cameraY, double cameraZ, Operation<Void> original) {
        if (!UnderSeaFog.underTheSea(Minecraft.getInstance().gameRenderer.getMainCamera())) {
            original.call(renderer, poseStack, frustumMatrix, projectionMatrix, partialTick, cameraX, cameraY, cameraZ);
        }
    }
}
