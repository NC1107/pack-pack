package dev.nc1107.packpack;

import net.minecraft.ChatFormatting;
import net.minecraft.network.chat.Component;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.TooltipFlag;

import java.util.List;

/**
 * The pack's coin, the quest book's reward. Nothing buys with it yet: it is a plain stackable item, so a later shop,
 * GregTech coins or loot bags can take it over.
 */
final class PpCoin extends Item {
    PpCoin() {
        super(new Item.Properties());
    }

    @Override
    public void appendHoverText(ItemStack stack, TooltipContext context, List<Component> lines, TooltipFlag flag) {
        lines.add(Component.translatable("item.packpack_tweaks.pp_coin.tooltip").withStyle(ChatFormatting.GRAY));
    }
}
