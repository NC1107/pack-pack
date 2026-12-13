package dev.nc1107.packpack.mixin;

import dev.nc1107.packpack.DeepHook;
import net.minecraft.world.entity.Entity;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Pseudo;
import org.spongepowered.asm.mixin.Shadow;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.ModifyArg;

/**
 * Tide's hook, which its rods and the vanilla rod it takes over cast, sinks when it is deep under water ({@link DeepHook})
 * the same way as the vanilla hook in FishingHookMixin: its tick is a copy of the vanilla one.
 */
@Pseudo
@Mixin(targets = "com.li64.tide.registries.entities.misc.fishing.TideFishingHook", remap = false)
public abstract class TideFishingHookMixin {
    @Shadow
    private int life;

    @ModifyArg(method = "tick", at = @At(value = "INVOKE", target = "setDeltaMovement(DDD)V"), index = 1, require = 1)
    private double packpack$sinkWhenDeep(double bobbing) {
        if (!DeepHook.deep((Entity) (Object) this)) {
            return bobbing;
        }
        life = 0;
        return DeepHook.sink(bobbing);
    }
}
