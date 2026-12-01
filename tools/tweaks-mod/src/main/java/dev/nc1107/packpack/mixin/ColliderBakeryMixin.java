package dev.nc1107.packpack.mixin;

import dev.nc1107.packpack.ContactLog;
import dev.ryanhcode.sable.api.block.BlockWithSubLevelCollisionCallback;
import dev.ryanhcode.sable.api.physics.callback.BlockSubLevelCollisionCallback;
import net.minecraft.world.level.block.state.BlockState;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Redirect;

/**
 * Sable only calls back the blocks that carry a collision callback, and few do, so a ship's propeller or a pane of glass
 * from another mod could touch the sea floor without any record. Every block state's collider is built here, so this is
 * the one place to give all of them the contact log's callback: what the block brought itself still runs after it.
 * It does so only on a server started with the property named by {@link ContactLog#EVERY_BLOCK_PROPERTY}, because the
 * callbacks are not free: the terrain shares its colliders with the ships, so every contact point calls into Java twice.
 */
@Mixin(targets = "dev.ryanhcode.sable.physics.impl.rapier.collider.RapierVoxelColliderBakery", remap = false)
public abstract class ColliderBakeryMixin {

    @Redirect(method = "buildPhysicsDataForBlock", remap = false, at = @At(value = "INVOKE", remap = false,
            target = "Ldev/ryanhcode/sable/api/block/BlockWithSubLevelCollisionCallback;sable$getCallback(Lnet/minecraft/world/level/block/state/BlockState;)Ldev/ryanhcode/sable/api/physics/callback/BlockSubLevelCollisionCallback;"))
    private BlockSubLevelCollisionCallback packpack$hearEveryBlock(BlockState state) {
        return ContactLog.callbackFor(BlockWithSubLevelCollisionCallback.sable$getCallback(state), ContactLog.hearsEveryBlock());
    }
}
