package dev.nc1107.packpack.mixin;

import dev.nc1107.packpack.SchoolingFish;
import net.minecraft.world.phys.Vec3;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Pseudo;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfoReturnable;

/**
 * Boids adds its separation, alignment and cohesion pulls to a fish's velocity every tick. Cohesion alone pulls at 0.4
 * times the distance to the fish ahead, several times the fish's top speed of 0.3, so each tick's pull replaced the
 * heading outright and a fish snapped to wherever the fish in its view cone were that tick: a school flipped back and
 * forth. Capped, the pulls still steer the same way and the school still gathers, but a fish turns, it does not snap.
 */
@Pseudo
@Mixin(targets = "com.leclowndu93150.boids.BoidsSimulation", remap = false)
public abstract class BoidsSteeringMixin {

    @Inject(method = "apply", at = @At("RETURN"), cancellable = true, require = 0, remap = false)
    private void packpack$capSteering(CallbackInfoReturnable<Vec3> cir) {
        cir.setReturnValue(SchoolingFish.capSteering(cir.getReturnValue()));
    }
}
