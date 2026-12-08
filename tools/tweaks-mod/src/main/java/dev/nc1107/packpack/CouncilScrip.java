package dev.nc1107.packpack;

import net.minecraft.ChatFormatting;
import net.minecraft.network.chat.Component;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.TooltipFlag;

import java.util.List;

/**
 * The Council's pay for field work, handed out by the quest book's field guide. Nothing buys with it yet: it stands in
 * until the pack settles on GregTech coins or loot bags, so it is a plain stackable item a later version can convert.
 */
final class CouncilScrip extends Item {
    CouncilScrip() {
        super(new Item.Properties());
    }

    @Override
    public void appendHoverText(ItemStack stack, TooltipContext context, List<Component> lines, TooltipFlag flag) {
        lines.add(Component.translatable("item.packpack_tweaks.council_scrip.tooltip").withStyle(ChatFormatting.GRAY));
        lines.add(Component.translatable("item.packpack_tweaks.council_scrip.tooltip.later").withStyle(ChatFormatting.DARK_GRAY));
    }
}
