package dev.nc1107.packpack;

import net.minecraft.core.component.DataComponentType;
import net.minecraft.core.component.DataComponents;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.world.Container;
import net.minecraft.world.item.ItemStack;
import net.neoforged.bus.api.SubscribeEvent;
import net.neoforged.fml.common.EventBusSubscriber;
import net.neoforged.neoforge.event.entity.player.PlayerEvent;

import java.util.List;

/**
 * The steel-lined helmet is crafted from a copper helmet (steel_suit.js), and the recipe's result is a fresh helmet, so
 * what the player had put into the old one is carried over here: its wear, its enchantments and its anvil cost.
 */
@EventBusSubscriber(modid = PackPackTweaks.MOD_ID)
public final class LinedHelmet {
    static final ResourceLocation COPPER_HELMET = ResourceLocation.parse("create:copper_diving_helmet");
    private static final List<DataComponentType<?>> CARRIED = List.of(DataComponents.DAMAGE, DataComponents.ENCHANTMENTS,
            DataComponents.REPAIR_COST);

    private LinedHelmet() {
    }

    @SubscribeEvent
    public static void onCrafted(PlayerEvent.ItemCraftedEvent event) {
        ItemStack result = event.getCrafting();
        if (!SuitRating.steelLined(result)) {
            return;
        }
        Container grid = event.getInventory();
        for (int slot = 0; slot < grid.getContainerSize(); slot++) {
            ItemStack ingredient = grid.getItem(slot);
            if (BuiltInRegistries.ITEM.getKey(ingredient.getItem()).equals(COPPER_HELMET)) {
                carryOver(ingredient, result);
                return;
            }
        }
    }

    /** Copies the wear, enchantments and anvil cost of the copper helmet onto the lined one. */
    static void carryOver(ItemStack copper, ItemStack lined) {
        for (DataComponentType<?> type : CARRIED) {
            copy(copper, lined, type);
        }
    }

    private static <T> void copy(ItemStack from, ItemStack to, DataComponentType<T> type) {
        T value = from.get(type);
        if (value != null) {
            to.set(type, value);
        }
    }
}
