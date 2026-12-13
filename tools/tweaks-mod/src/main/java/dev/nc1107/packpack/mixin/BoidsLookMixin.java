package dev.nc1107.packpack.mixin;

import dev.nc1107.packpack.SchoolingFish;
import net.minecraft.commands.arguments.EntityAnchorArgument;
import net.minecraft.world.entity.Mob;
import net.minecraft.world.phys.Vec3;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Pseudo;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Redirect;

/**
 * Boids points a fish straight along its velocity every tick, so any kick to the velocity shows as a snap: the push
 * back into the water over the floor or under the surface, and the first tick a slowed fish is fast enough to be
 * turned again, its old heading kept until then. The fish turns towards its velocity at a fish's pace instead.
 */
@Pseudo
@Mixin(targets = "com.leclowndu93150.boids.goals.LimitSpeedAndLookInVelocityDirectionGoal", remap = false)
public abstract class BoidsLookMixin {

    @Redirect(method = "tick", require = 0, remap = false, at = @At(value = "INVOKE",
            target = "Lnet/minecraft/world/entity/Mob;lookAt(Lnet/minecraft/commands/arguments/EntityAnchorArgument$Anchor;Lnet/minecraft/world/phys/Vec3;)V"))
    private void packpack$turnTowards(Mob fish, EntityAnchorArgument.Anchor anchor, Vec3 target) {
        SchoolingFish.turnTowards(fish, fish.getDeltaMovement());
    }
}
