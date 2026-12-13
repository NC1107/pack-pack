package dev.nc1107.packpack.mixin;

import dev.nc1107.packpack.OuterSea;
import dev.nc1107.packpack.SchoolingFish;
import net.minecraft.core.BlockPos;
import net.minecraft.util.RandomSource;
import net.minecraft.world.entity.EntityType;
import net.minecraft.world.entity.MobSpawnType;
import net.minecraft.world.level.ServerLevelAccessor;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Pseudo;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfoReturnable;

/**
 * Hybrid Aquatic's fish spawn in a band of water around its sea level, which here is a band over
 * the floor. Schooling fish may also spawn anywhere in the water around a player, so a school
 * swims past in the open water and not only along the floor. Every other kind of fish keeps the
 * mod's own rule.
 */
@Pseudo
@Mixin(targets = "dev.hybridlabs.hapi.entity.base.aquatic.BaseFishEntity$Companion", remap = false)
public abstract class HapiSchoolingSpawnMixin {

    @Inject(method = {"canSpawn", "canShallowSpawn", "canNightSpawn"}, at = @At("HEAD"), cancellable = true, require = 0,
            remap = false)
    private void packpack$schoolsInTheOpenWater(EntityType<?> type, ServerLevelAccessor level, MobSpawnType reason, BlockPos pos,
                                                RandomSource random, CallbackInfoReturnable<Boolean> cir) {
        if (type.is(SchoolingFish.TAG) && OuterSea.level(level) != null && level.isWaterAt(pos)
                && level.isWaterAt(pos.above()) && SchoolingFish.inTheColumnAroundAPlayer(level, pos)) {
            cir.setReturnValue(true);
        }
    }
}
