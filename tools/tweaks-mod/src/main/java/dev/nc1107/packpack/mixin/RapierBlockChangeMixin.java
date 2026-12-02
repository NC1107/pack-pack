package dev.nc1107.packpack.mixin;

import dev.nc1107.packpack.SableNoLoad;
import dev.ryanhcode.sable.physics.chunk.VoxelNeighborhoodState;
import dev.ryanhcode.sable.util.LevelAccelerator;
import net.minecraft.core.BlockPos;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.chunk.LevelChunk;
import org.spongepowered.asm.mixin.Final;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Shadow;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Redirect;

/**
 * Sable's physics hears of every block that changes in a server level, and reads the neighbours of each in two
 * ways: through its accelerator (the neighbourhood states) and through {@code ServerLevel.getBlockState} (the
 * collider of the neighbour itself). Both load a neighbouring chunk that is not there yet and wait for it, so both
 * go through {@link SableNoLoad} here, and only here: tracking a chunk and assembling a ship still load.
 */
@Mixin(targets = "dev.ryanhcode.sable.physics.impl.rapier.RapierPhysicsPipeline", remap = false)
public abstract class RapierBlockChangeMixin {

    @Shadow
    @Final
    private LevelAccelerator accelerator;

    @Redirect(method = "handleBlockChange", remap = false, require = 2, at = @At(value = "INVOKE", remap = false,
            target = "Ldev/ryanhcode/sable/physics/chunk/VoxelNeighborhoodState;getState(Ldev/ryanhcode/sable/util/LevelAccelerator;Lnet/minecraft/core/BlockPos;Lnet/minecraft/world/level/chunk/LevelChunk;)Ldev/ryanhcode/sable/physics/chunk/VoxelNeighborhoodState;"))
    private VoxelNeighborhoodState packpack$neighbourhood(LevelAccelerator level, BlockPos pos, LevelChunk chunk) {
        return SableNoLoad.neighbourhood(level, pos, chunk);
    }

    @Redirect(method = "handleBlockChange", remap = false, require = 1, at = @At(value = "INVOKE", remap = false,
            target = "Lnet/minecraft/server/level/ServerLevel;getBlockState(Lnet/minecraft/core/BlockPos;)Lnet/minecraft/world/level/block/state/BlockState;"))
    private BlockState packpack$neighbour(ServerLevel level, BlockPos pos) {
        return SableNoLoad.neighbour(accelerator, level, pos);
    }
}
