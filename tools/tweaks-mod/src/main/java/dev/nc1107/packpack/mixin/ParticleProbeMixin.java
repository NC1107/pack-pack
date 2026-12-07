package dev.nc1107.packpack.mixin;

import com.mojang.logging.LogUtils;
import java.util.Map;
import java.util.TreeMap;
import java.util.concurrent.ConcurrentHashMap;
import net.minecraft.client.particle.Particle;
import net.minecraft.client.particle.ParticleEngine;
import org.slf4j.Logger;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Unique;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

/**
 * A test aid for the particle load in kelp forests: with -Dpackpack.particleProbe=true the client logs, every ten
 * seconds, how many particles of each class were added in that time and how many are alive (PPPARTICLES lines).
 * Without the property it does nothing.
 */
@Mixin(ParticleEngine.class)
public abstract class ParticleProbeMixin {
    @Unique
    private static final boolean PACKPACK_ON = Boolean.getBoolean("packpack.particleProbe");
    @Unique
    private static final long PACKPACK_WINDOW_NANOS = 10_000_000_000L;
    @Unique
    private static final Logger PACKPACK_LOG = LogUtils.getLogger();
    @Unique
    private static final Map<String, Integer> PACKPACK_ADDED = new ConcurrentHashMap<>();
    @Unique
    private static volatile long packpack$windowStart = System.nanoTime();

    @Inject(method = "add(Lnet/minecraft/client/particle/Particle;)V", at = @At("HEAD"))
    private void packpack$count(Particle particle, CallbackInfo ci) {
        if (!PACKPACK_ON) {
            return;
        }
        PACKPACK_ADDED.merge(particle.getClass().getName(), 1, Integer::sum);
        long now = System.nanoTime();
        if (now - packpack$windowStart < PACKPACK_WINDOW_NANOS) {
            return;
        }
        packpack$windowStart = now;
        PACKPACK_LOG.info("PPPARTICLES alive={} added_in_10s={}", ((ParticleEngine) (Object) this).countParticles(),
                new TreeMap<>(PACKPACK_ADDED));
        PACKPACK_ADDED.clear();
    }
}
