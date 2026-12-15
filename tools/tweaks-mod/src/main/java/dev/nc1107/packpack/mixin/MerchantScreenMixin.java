package dev.nc1107.packpack.mixin;

import dev.nc1107.packpack.CouncilPrice;
import net.minecraft.client.gui.screens.inventory.MerchantScreen;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.trading.MerchantOffer;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Redirect;

/**
 * A pay slot holds one stack, so a council ware above a stack of coins is listed as a stack and the rest as the offer's
 * special price difference, which the vanilla row clamps away. The coins in the row are drawn with the whole price,
 * before the player puts any in the slot.
 */
@Mixin(MerchantScreen.class)
public abstract class MerchantScreenMixin {
    @Redirect(method = "render", at = @At(value = "INVOKE", target = "Lnet/minecraft/world/item/trading/MerchantOffer;getCostA()Lnet/minecraft/world/item/ItemStack;"))
    private ItemStack packpack$fullPrice(MerchantOffer offer) {
        return CouncilPrice.shown(offer, offer.getCostA());
    }

    @Redirect(method = "render", at = @At(value = "INVOKE", target = "Lnet/minecraft/world/item/trading/MerchantOffer;getBaseCostA()Lnet/minecraft/world/item/ItemStack;"))
    private ItemStack packpack$fullBasePrice(MerchantOffer offer) {
        return CouncilPrice.shown(offer, offer.getBaseCostA());
    }
}
