package dev.nc1107.packpack.mixin;

import dev.nc1107.packpack.ShutdownDrain;
import java.util.function.BooleanSupplier;
import net.minecraft.server.level.ChunkMap;
import net.minecraft.server.level.ServerLevel;
import org.spongepowered.asm.mixin.Final;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Shadow;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.ModifyVariable;

/**
 * Vanilla's stop can spin forever in the unload loop when a chunk is still being generated (client-boot hung
 * 900 s in about 4 percent of runs, the server thread busy in {@code processUnloads} after the world was saved,
 * and a player quitting a singleplayer world right after joining can hit it too). See {@link ShutdownDrain}.
 */
@Mixin(ChunkMap.class)
public abstract class ChunkMapShutdownMixin {

    @Shadow
    @Final
    ServerLevel level;

    @ModifyVariable(method = "processUnloads", at = @At("HEAD"), argsOnly = true)
    private BooleanSupplier packpack$boundTheUnloadsWhileStopping(BooleanSupplier hasMoreTime) {
        return ShutdownDrain.bound(hasMoreTime, level.getServer().isRunning(), System::nanoTime);
    }
}
