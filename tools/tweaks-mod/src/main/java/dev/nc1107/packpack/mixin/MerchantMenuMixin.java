package dev.nc1107.packpack.mixin;

import net.minecraft.world.entity.Entity;
import net.minecraft.world.inventory.MerchantMenu;
import net.minecraft.world.item.trading.Merchant;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Shadow;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

/**
 * The merchant menu plays its trade sound by casting the merchant to an entity, so a shift click on the result of a
 * trade with a block, the Council's requisition terminal, threw. A merchant that is no entity plays its own sound.
 */
@Mixin(MerchantMenu.class)
public abstract class MerchantMenuMixin {
    @Shadow
    private Merchant trader;

    @Inject(method = "playTradeSound", at = @At("HEAD"), cancellable = true)
    private void packpack$blockMerchantsPlayTheirOwn(CallbackInfo ci) {
        if (!(trader instanceof Entity)) {
            ci.cancel();
        }
    }
}
