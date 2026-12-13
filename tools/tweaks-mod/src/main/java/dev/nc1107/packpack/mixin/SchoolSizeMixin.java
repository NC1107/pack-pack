package dev.nc1107.packpack.mixin;

import dev.nc1107.packpack.SchoolingFish;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Pseudo;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfoReturnable;

/**
 * How many fish one school holds. Vanilla cod, salmon and tropical fish stop at 4, 5 and 9, and
 * Hybrid Aquatic's schooling fish at 12, which reads as a few fish, not as a school, in an ocean
 * this big. Vanilla's spawn size follows its school size, so it grows with it.
 */
@Pseudo
@Mixin(targets = {
        "net.minecraft.world.entity.animal.AbstractSchoolingFish",
        "net.minecraft.world.entity.animal.Salmon",
        "net.minecraft.world.entity.animal.TropicalFish",
        "net.minecraft.world.entity.animal.Cod",
        "dev.hybridlabs.hapi.entity.base.aquatic.BaseSchoolingFishEntity",
}, remap = false)
public abstract class SchoolSizeMixin {

    @Inject(method = {"getMaxSchoolSize", "getMaxGroupSize"}, at = @At("RETURN"), require = 0, cancellable = true, remap = false)
    private void packpack$biggerSchool(CallbackInfoReturnable<Integer> cir) {
        cir.setReturnValue(SchoolingFish.biggerSchool(cir.getReturnValue()));
    }
}
