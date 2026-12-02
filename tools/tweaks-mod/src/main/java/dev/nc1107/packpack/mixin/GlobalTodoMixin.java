package dev.nc1107.packpack.mixin;

import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
import org.spongepowered.asm.mixin.Final;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Mutable;
import org.spongepowered.asm.mixin.Shadow;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

/**
 * Lost Cities queues work for the server thread (POI blocks and the like) in {@code GlobalTodo} from every
 * worldgen thread, and keeps the queues and the per-dimension instances in plain HashMaps. Two threads in
 * {@code compute} at once throw a ConcurrentModificationException, and the chunk is left out of the world
 * ("Error generating chunk -12,86: null"), a hole in a city. Concurrent maps make the same calls safe.
 */
@Mixin(targets = "mcjty.lostcities.worldgen.GlobalTodo", remap = false)
public abstract class GlobalTodoMixin {

    @Shadow
    @Final
    @Mutable
    private Map<?, ?> todoQueues;

    @Shadow
    @Final
    @Mutable
    private static Map<?, ?> instances;

    @Inject(method = "<init>", at = @At("RETURN"))
    private void packpack$concurrentQueues(CallbackInfo ci) {
        this.todoQueues = new ConcurrentHashMap<>();
    }

    @Inject(method = "<clinit>", at = @At("RETURN"))
    private static void packpack$concurrentInstances(CallbackInfo ci) {
        instances = new ConcurrentHashMap<>();
    }
}
