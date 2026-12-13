package dev.nc1107.packpack.mixin;

import com.mojang.logging.LogUtils;
import dev.nc1107.packpack.ShutdownDrain;
import java.util.function.BooleanSupplier;
import net.minecraft.server.level.ChunkMap;
import net.minecraft.server.level.ServerLevel;
import org.spongepowered.asm.mixin.Final;
import org.slf4j.Logger;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Shadow;
import org.spongepowered.asm.mixin.Unique;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.ModifyVariable;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfoReturnable;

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

    @Unique
    private static final Logger PACKPACK_LOGGER = LogUtils.getLogger();

    @Unique
    private final ShutdownDrain packpack$drain = new ShutdownDrain();

    @Inject(method = "hasWork", at = @At("HEAD"), cancellable = true)
    private void packpack$stopWaitingForAStuckChunk(CallbackInfoReturnable<Boolean> cir) {
        if (packpack$drain.giveUp(level.getServer().isRunning(), System.nanoTime())) {
            PACKPACK_LOGGER.warn("Giving up on chunks still in flight after {} s of stopping {}",
                ShutdownDrain.GRACE_NANOS / 1_000_000_000L, level.dimension().location());
            cir.setReturnValue(false);
        }
    }

    @ModifyVariable(method = "processUnloads", at = @At("HEAD"), argsOnly = true)
    private BooleanSupplier packpack$boundTheUnloadsWhileStopping(BooleanSupplier hasMoreTime) {
        return ShutdownDrain.bound(hasMoreTime, level.getServer().isRunning(), System::nanoTime);
    }
}
