package dev.nc1107.packpack.mixin;

import dev.nc1107.packpack.ToxicTint;
import dev.nc1107.packpack.Toxicity;
import net.minecraft.client.Minecraft;
import net.minecraft.client.renderer.LightTexture;
import net.minecraft.world.level.Level;
import org.joml.Vector3f;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.ModifyVariable;

/** Sunlight through the poisoned air is yellowed (ToxicTint): the lightmap's sky light colour is the first Vector3f. */
@Mixin(LightTexture.class)
public abstract class ToxicSunlightMixin {

    @ModifyVariable(method = "updateLightTexture", at = @At("STORE"), ordinal = 0)
    private Vector3f packpack$yellowedSunlight(Vector3f skyLight) {
        if (Minecraft.getInstance().level == null || Minecraft.getInstance().level.dimension() != Level.OVERWORLD) {
            return skyLight;
        }
        float[] tinted = ToxicTint.sunlight(skyLight.x(), skyLight.y(), skyLight.z(), Toxicity.client());
        return skyLight.set(tinted[0], tinted[1], tinted[2]);
    }
}
