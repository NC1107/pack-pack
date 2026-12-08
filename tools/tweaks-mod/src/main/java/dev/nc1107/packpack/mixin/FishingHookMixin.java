package dev.nc1107.packpack.mixin;

import dev.nc1107.packpack.DeepHook;
import net.minecraft.world.entity.projectile.FishingHook;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Shadow;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.ModifyArg;

/**
 * The vanilla hook, which Aquaculture's bobber is, sinks when it is deep under water ({@link DeepHook}). The bobbing
 * is the one motion the tick sets from three numbers. A hook resting on the floor would be discarded after a minute
 * on the ground, so that count is kept at zero while it is deep.
 */
@Mixin(FishingHook.class)
public abstract class FishingHookMixin {
    @Shadow
    private int life;

    @ModifyArg(method = "tick", at = @At(value = "INVOKE", target = "setDeltaMovement(DDD)V"), index = 1, require = 1)
    private double packpack$sinkWhenDeep(double bobbing) {
        if (!DeepHook.deep((FishingHook) (Object) this)) {
            return bobbing;
        }
        life = 0;
        return DeepHook.sink(bobbing);
    }
}
