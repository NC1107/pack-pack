package dev.nc1107.packpack;

import java.util.List;
import net.minecraft.ChatFormatting;
import net.minecraft.network.chat.Component;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.TooltipFlag;

/**
 * A wreck's flight recorder, found in the chests of the sea's wrecks and nowhere else: it has no recipe, no ware sells
 * it and no fishing line brings it up. A council terminal buys it for coins ({@link CouncilRules#BUYBACKS}).
 */
final class BlackBox extends Item {
    BlackBox() {
        super(new Item.Properties().stacksTo(16));
    }

    @Override
    public void appendHoverText(ItemStack stack, TooltipContext context, List<Component> lines, TooltipFlag flag) {
        lines.add(Component.translatable("item.packpack_tweaks.black_box.tooltip").withStyle(ChatFormatting.GRAY));
    }
}
