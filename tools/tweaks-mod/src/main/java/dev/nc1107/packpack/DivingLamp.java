package dev.nc1107.packpack;

import net.minecraft.network.chat.Component;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.TooltipFlag;

import java.util.List;

/**
 * A lamp for the dark below. The item does nothing itself: the client-side LambDynamicLights lights the water around
 * whoever holds it, from the item light in assets/packpack_tweaks/dynamiclights/item/diving_lamp.json.
 */
final class DivingLamp extends Item {
    DivingLamp() {
        super(new Item.Properties().stacksTo(1));
    }

    @Override
    public void appendHoverText(ItemStack stack, TooltipContext context, List<Component> lines, TooltipFlag flag) {
        lines.add(Component.translatable("item.packpack_tweaks.diving_lamp.tooltip"));
    }
}
