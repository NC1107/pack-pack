package dev.nc1107.packpack.mixin;

import dev.nc1107.packpack.CouncilPrice;
import net.minecraft.world.inventory.MerchantContainer;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.trading.Merchant;
import net.minecraft.world.item.trading.MerchantOffer;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Shadow;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

/**
 * The client works out the goods in the result slot itself, from the stack in the pay slot, and knows nothing of the
 * coins a council ware asks of the pockets besides it. Without this the goods show with the pockets short, and the
 * server, which refuses the trade, never sends a slot to take them away.
 */
@Mixin(MerchantContainer.class)
public abstract class MerchantContainerMixin {
    @Shadow
    private Merchant merchant;
    @Shadow
    private MerchantOffer activeOffer;

    @Inject(method = "updateSellItem", at = @At("TAIL"))
    private void packpack$noGoodsForShortPockets(CallbackInfo ci) {
        MerchantContainer container = (MerchantContainer) (Object) this;
        if (merchant.isClientSide() && activeOffer != null && !container.getItem(2).isEmpty() && merchant.getTradingPlayer() != null
                && CouncilPrice.pocketsShort(activeOffer, merchant.getTradingPlayer())) {
            container.setItem(2, ItemStack.EMPTY);
        }
    }
}
