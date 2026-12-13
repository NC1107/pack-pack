package dev.nc1107.packpack.mixin;

import net.minecraft.core.BlockPos;
import net.minecraft.world.entity.Mob;
import net.minecraft.world.level.pathfinder.NodeEvaluator;
import net.minecraft.world.level.pathfinder.PathType;
import net.minecraft.world.level.pathfinder.PathfindingContext;
import net.minecraft.world.level.pathfinder.SwimNodeEvaluator;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfoReturnable;

/**
 * Swimmers plan their paths with this evaluator, and it calls a node open water when every block the mob would fill
 * holds water. A waterlogged block with a collision box (a glass sponge, sea pickles, iron bars) holds water too, so a
 * path could run straight through a bed of them, and big sharks and orcas started among glass sponges sometimes
 * pressed against the boxes for the whole 45 seconds of a test. A node the mob would collide with is blocked here, as
 * stone is. Kelp, seagrass and Hybrid Aquatic's seaweeds have no collision box and stay open water.
 */
@Mixin(SwimNodeEvaluator.class)
public abstract class SwimNodeEvaluatorMixin extends NodeEvaluator {

    @Inject(method = "getPathTypeOfMob", at = @At("RETURN"), cancellable = true)
    private void packpack$blockedByCollisionBoxes(PathfindingContext context, int x, int y, int z, Mob mob,
                                                  CallbackInfoReturnable<PathType> cir) {
        if (cir.getReturnValue() != PathType.WATER) {
            return;
        }
        BlockPos.MutableBlockPos pos = new BlockPos.MutableBlockPos();
        for (int i = x; i < x + this.entityWidth; i++) {
            for (int j = y; j < y + this.entityHeight; j++) {
                for (int k = z; k < z + this.entityDepth; k++) {
                    pos.set(i, j, k);
                    if (!context.getBlockState(pos).getCollisionShape(context.level(), pos).isEmpty()) {
                        cir.setReturnValue(PathType.BLOCKED);
                        return;
                    }
                }
            }
        }
    }
}
