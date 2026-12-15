package dev.nc1107.packpack;

import net.minecraft.world.entity.player.Player;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.trading.MerchantOffer;

/** The coins a terminal's row asks for as the screen draws them, for the mixin in another package. */
public final class CouncilPrice {
    private CouncilPrice() {
    }

    /** The cost stack of a row with the coins above one stack added back; any other offer's cost as it is. */
    public static ItemStack shown(MerchantOffer offer, ItemStack cost) {
        if (!cost.is(CouncilTrader.item(CouncilRules.COIN)) || offer.getSpecialPriceDiff() <= 0) {
            return cost;
        }
        return cost.copyWithCount(cost.getCount() + offer.getSpecialPriceDiff());
    }

    /** Whether the buyer's pockets lack the coins above one stack that a row asks for besides the stack in the slot. */
    public static boolean pocketsShort(MerchantOffer offer, Player buyer) {
        return offer.getBaseCostA().is(CouncilTrader.item(CouncilRules.COIN)) && offer.getSpecialPriceDiff() > 0
                && buyer.getInventory().countItem(CouncilTrader.item(CouncilRules.COIN)) < offer.getSpecialPriceDiff();
    }
}
