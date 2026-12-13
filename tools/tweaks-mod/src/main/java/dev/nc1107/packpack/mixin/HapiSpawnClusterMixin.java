package dev.nc1107.packpack.mixin;

import dev.nc1107.packpack.SchoolingFish;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Pseudo;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfoReturnable;

/**
 * How many fish of a kind spawn together. Each Hybrid Aquatic schooling fish sets its own, 1 to 12,
 * apart from the school size the base class gives, so the same factor goes on each.
 */
@Pseudo
@Mixin(targets = {
        "dev.hybridlabs.aquatic.entity.fish.DamselfishEntity",
        "dev.hybridlabs.aquatic.entity.fish.DanioEntity",
        "dev.hybridlabs.aquatic.entity.fish.FlashlightFishEntity",
        "dev.hybridlabs.aquatic.entity.fish.FlyingFishEntity",
        "dev.hybridlabs.aquatic.entity.fish.HerringEntity",
        "dev.hybridlabs.aquatic.entity.fish.MackerelEntity",
        "dev.hybridlabs.aquatic.entity.fish.MahiEntity",
        "dev.hybridlabs.aquatic.entity.fish.NeedlefishEntity",
        "dev.hybridlabs.aquatic.entity.fish.PiranhaEntity",
        "dev.hybridlabs.aquatic.entity.fish.PupfishEntity",
        "dev.hybridlabs.aquatic.entity.fish.RockfishEntity",
        "dev.hybridlabs.aquatic.entity.fish.SeahorseEntity",
        "dev.hybridlabs.aquatic.entity.fish.ShinerEntity",
        "dev.hybridlabs.aquatic.entity.fish.SquirrelfishEntity",
        "dev.hybridlabs.aquatic.entity.fish.SurgeonfishEntity",
        "dev.hybridlabs.aquatic.entity.fish.TetraEntity",
        "dev.hybridlabs.aquatic.entity.fish.TigerBarbEntity",
        "dev.hybridlabs.aquatic.entity.fish.TrevallyEntity",
        "dev.hybridlabs.aquatic.entity.fish.TunaEntity",
}, remap = false)
public abstract class HapiSpawnClusterMixin {

    @Inject(method = "getMaxSpawnClusterSize", at = @At("RETURN"), require = 0, cancellable = true, remap = false)
    private void packpack$biggerCluster(CallbackInfoReturnable<Integer> cir) {
        cir.setReturnValue(SchoolingFish.biggerSchool(cir.getReturnValue()));
    }
}
