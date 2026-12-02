package dev.nc1107.packpack.mixin;

import dev.nc1107.packpack.SableNoLoad;
import net.minecraft.world.level.Level;
import net.minecraft.world.level.chunk.EmptyLevelChunk;
import net.minecraft.world.level.chunk.LevelChunk;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Unique;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Redirect;

/**
 * The last line of {@code grabChunkFast} asks the level for a chunk Sable found no loaded holder for, and a server
 * level answers by loading it and waiting. {@link SableNoLoad} says when that wait is not worth it.
 */
@Mixin(targets = "dev.ryanhcode.sable.util.LevelAccelerator", remap = false)
public abstract class LevelAcceleratorMixin {

    @Unique
    private EmptyLevelChunk packpack$standIn;

    // Ordinal 0 is the client's branch, which has the chunk by definition.
    @Redirect(method = "grabChunkFast", remap = false, require = 1, at = @At(value = "INVOKE", remap = false, ordinal = 1,
            target = "Lnet/minecraft/world/level/Level;getChunk(II)Lnet/minecraft/world/level/chunk/LevelChunk;"))
    private LevelChunk packpack$absentChunk(Level level, int chunkX, int chunkZ) {
        if (SableNoLoad.standInWanted() && packpack$standIn == null) {
            packpack$standIn = SableNoLoad.newStandIn(level);
        }
        return SableNoLoad.absent(level, chunkX, chunkZ, packpack$standIn);
    }
}
