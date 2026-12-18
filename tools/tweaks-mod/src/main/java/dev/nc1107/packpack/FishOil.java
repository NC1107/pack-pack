package dev.nc1107.packpack;

import java.util.List;
import net.minecraft.ChatFormatting;
import net.minecraft.network.chat.Component;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.TooltipFlag;

/**
 * Fish rendered down in the galley's cooking pot or pressed in a basin (pack/kubejs/server_scripts/fish_oil.js): the
 * second fuel beside the dried kelp block, so kelp is not both the fire and the wood. Its burn time is a NeoForge data
 * map (data/neoforge/data_maps/item/furnace_fuels.json), which the furnace, GregTech's solid boilers and Create's blaze
 * burner all read.
 */
final class FishOil extends Item {
    FishOil() {
        super(new Item.Properties());
    }

    @Override
    public void appendHoverText(ItemStack stack, TooltipContext context, List<Component> lines, TooltipFlag flag) {
        lines.add(Component.translatable("item.packpack_tweaks.fish_oil.tooltip").withStyle(ChatFormatting.GRAY));
    }
}
