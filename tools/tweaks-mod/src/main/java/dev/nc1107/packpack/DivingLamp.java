package dev.nc1107.packpack;

import net.minecraft.network.chat.Component;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.TooltipFlag;
import net.neoforged.bus.api.IEventBus;
import net.neoforged.neoforge.registries.DeferredItem;
import net.neoforged.neoforge.registries.DeferredRegister;

import java.util.List;

/**
 * A lamp for the dark below. The item does nothing itself: the client-side LambDynamicLights lights the water around
 * whoever holds it, from the item light in assets/packpack_tweaks/dynamiclights/item/diving_lamp.json.
 */
public final class DivingLamp {
    private static final DeferredRegister.Items ITEMS = DeferredRegister.createItems(PackPackTweaks.MOD_ID);

    public static final DeferredItem<Item> DIVING_LAMP = ITEMS.register("diving_lamp", () -> new Lamp(new Item.Properties().stacksTo(1)));

    private DivingLamp() {
    }

    public static void register(IEventBus modBus) {
        ITEMS.register(modBus);
    }

    private static final class Lamp extends Item {
        Lamp(Properties properties) {
            super(properties);
        }

        @Override
        public void appendHoverText(ItemStack stack, TooltipContext context, List<Component> lines, TooltipFlag flag) {
            lines.add(Component.translatable("item.packpack_tweaks.diving_lamp.tooltip"));
        }
    }
}
