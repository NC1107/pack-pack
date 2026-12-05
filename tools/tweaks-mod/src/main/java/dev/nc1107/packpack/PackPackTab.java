package dev.nc1107.packpack;

import java.util.HashSet;
import java.util.Set;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.core.registries.Registries;
import net.minecraft.network.chat.Component;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.world.item.CreativeModeTab;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.ItemStack;
import net.neoforged.bus.api.IEventBus;
import net.neoforged.neoforge.registries.DeferredHolder;
import net.neoforged.neoforge.registries.DeferredRegister;

/**
 * The "Pack Pack" creative tab, which is also what JEI lists the mod's items from.
 * Nothing the mod registers is admin-only: every item is something a player makes, finds or is handed in the game.
 */
final class PackPackTab {
    private static final DeferredRegister<CreativeModeTab> TABS =
            DeferredRegister.create(Registries.CREATIVE_MODE_TAB, PackPackTweaks.MOD_ID);

    static final DeferredHolder<CreativeModeTab, CreativeModeTab> TAB = TABS.register("pack_pack",
            () -> CreativeModeTab.builder()
                    .title(Component.translatable("itemGroup." + PackPackTweaks.MOD_ID))
                    .icon(() -> new ItemStack(RelicThruster.ITEM.get()))
                    .displayItems((parameters, output) -> {
                        Set<ResourceLocation> shown = new HashSet<>();
                        for (String path : TabOrder.ITEMS) {
                            ResourceLocation id = ResourceLocation.fromNamespaceAndPath(PackPackTweaks.MOD_ID, path);
                            shown.add(id);
                            output.accept(BuiltInRegistries.ITEM.get(id));
                        }
                        for (Item item : BuiltInRegistries.ITEM) {
                            ResourceLocation id = BuiltInRegistries.ITEM.getKey(item);
                            if (id.getNamespace().equals(PackPackTweaks.MOD_ID) && !shown.contains(id)) {
                                output.accept(item);
                            }
                        }
                    })
                    .build());

    private PackPackTab() {
    }

    static void register(IEventBus modBus) {
        TABS.register(modBus);
        PackPackItems.ITEMS.register(modBus);
    }
}
