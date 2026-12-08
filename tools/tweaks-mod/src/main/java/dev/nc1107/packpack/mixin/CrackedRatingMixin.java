package dev.nc1107.packpack.mixin;

import dev.nc1107.packpack.RamRule;
import java.util.Map;
import java.util.UUID;
import net.minecraft.core.BlockPos;
import org.spongepowered.asm.mixin.Final;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Pseudo;
import org.spongepowered.asm.mixin.Shadow;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfoReturnable;

/**
 * Deep Seas' cracks leak and look bad but leave a block's depth rating as it was, so a cracked hull is as safe as a
 * sound one and a ram, which never breaks a plate, would cost nothing. A cracked block holds less
 * ({@link RamRule#crackedRating}) until a wrench mends it: the sub's hull limit drops, and taken deeper than that
 * Deep Seas' own pressure cracks spread from there.
 */
@Pseudo
@Mixin(targets = "com.maxenonyme.createsubmarine.submarine.system.SubmarinePressureSystem", remap = false)
public abstract class CrackedRatingMixin {

    @Shadow
    @Final
    private static Map<UUID, Map<BlockPos, Integer>> CRACK_LEVELS;

    @Inject(method = "effectiveDepth", at = @At("RETURN"), cancellable = true, require = 1)
    private static void packpack$crackedRating(UUID ship, BlockPos pos, int rated, CallbackInfoReturnable<Integer> cir) {
        Map<BlockPos, Integer> cracks = CRACK_LEVELS.get(ship);
        int level = cracks == null ? 0 : cracks.getOrDefault(pos, 0);
        if (level > 0) {
            cir.setReturnValue(RamRule.crackedRating(cir.getReturnValue(), level));
        }
    }
}
