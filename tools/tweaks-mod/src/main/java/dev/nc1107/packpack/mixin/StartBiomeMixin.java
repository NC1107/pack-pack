package dev.nc1107.packpack.mixin;

import dev.nc1107.packpack.StartBiome;
import java.util.HashMap;
import java.util.Map;
import net.minecraft.core.Holder;
import net.minecraft.resources.ResourceKey;
import net.minecraft.world.level.biome.Biome;
import net.minecraft.world.level.biome.BiomeSource;
import net.minecraft.world.level.biome.Climate;
import net.minecraft.world.level.biome.MultiNoiseBiomeSource;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Unique;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfoReturnable;

/**
 * Applies {@link StartBiome} where every biome of the world is chosen: chunk generation fills its biomes from this
 * method, and so do locate and the biome tests for chunks not yet made. The pack's overworld is the only multi-noise
 * source with frozen oceans in it.
 */
@Mixin(MultiNoiseBiomeSource.class)
public abstract class StartBiomeMixin {

    /** By biome id, the source's own holders the start's biomes are swapped for. Built once, read from many threads. */
    @Unique
    private volatile Map<String, Holder<Biome>> packpack$byId;

    @Inject(method = "getNoiseBiome(IIILnet/minecraft/world/level/biome/Climate$Sampler;)Lnet/minecraft/core/Holder;",
            at = @At("RETURN"), cancellable = true)
    private void packpack$noFrozenStart(int x, int y, int z, Climate.Sampler sampler, CallbackInfoReturnable<Holder<Biome>> cir) {
        if (!StartBiome.near(x, z)) {
            return;
        }
        cir.getReturnValue().unwrapKey()
                .flatMap(key -> StartBiome.thawed(key.location().toString()))
                .map(id -> packpack$holders().get(id))
                .ifPresent(cir::setReturnValue);
    }

    @Unique
    private Map<String, Holder<Biome>> packpack$holders() {
        Map<String, Holder<Biome>> known = packpack$byId;
        if (known == null) {
            Map<String, Holder<Biome>> built = new HashMap<>();
            for (Holder<Biome> holder : ((BiomeSource) (Object) this).possibleBiomes()) {
                holder.unwrapKey().map(ResourceKey::location).ifPresent(id -> built.put(id.toString(), holder));
            }
            known = Map.copyOf(built);
            packpack$byId = known;
        }
        return known;
    }
}
