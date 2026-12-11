package dev.nc1107.packpack;

import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.entity.player.Inventory;
import net.minecraft.world.item.ItemStack;
import net.neoforged.bus.api.EventPriority;
import net.neoforged.bus.api.SubscribeEvent;
import net.neoforged.fml.common.EventBusSubscriber;
import net.neoforged.neoforge.event.entity.player.PlayerEvent;

/**
 * Keeps the quest book out of the hand a player respawns with. FTB Quests hands the book back to the new player after a
 * death with a plain addItem, which fills the first free slot, so it lands in the selected one, and a right-click on the
 * ship's wheel with it in hand could open the book instead of taking control. (A new player's book is placed by the
 * start's datapack, in the last hotbar slot.) Runs after the handlers that fill the inventory, such as the diving kit.
 */
@EventBusSubscriber(modid = PackPackTweaks.MOD_ID)
public final class QuestBookHand {
    private static final ResourceLocation BOOK = ResourceLocation.fromNamespaceAndPath("ftbquests", "book");
    private static final int HOTBAR = 9;

    private QuestBookHand() {
    }

    @SubscribeEvent(priority = EventPriority.LOW)
    public static void onRespawn(PlayerEvent.PlayerRespawnEvent event) {
        if (event.isEndConquered() || !(event.getEntity() instanceof ServerPlayer player)) {
            return;
        }
        Inventory inventory = player.getInventory();
        ItemStack held = inventory.getItem(inventory.selected);
        if (!isBook(held)) {
            return;
        }
        int slot = freeSlot(inventory);
        if (slot >= 0) {
            inventory.setItem(slot, held);
            inventory.setItem(inventory.selected, ItemStack.EMPTY);
        }
    }

    static boolean isBook(ItemStack stack) {
        return !stack.isEmpty() && BuiltInRegistries.ITEM.getKey(stack.getItem()).equals(BOOK);
    }

    /** The last empty hotbar slot that is not the selected one, else the first empty slot of the main inventory, else -1. */
    private static int freeSlot(Inventory inventory) {
        for (int slot = HOTBAR - 1; slot >= 0; slot--) {
            if (slot != inventory.selected && inventory.getItem(slot).isEmpty()) {
                return slot;
            }
        }
        for (int slot = HOTBAR; slot < inventory.items.size(); slot++) {
            if (inventory.getItem(slot).isEmpty()) {
                return slot;
            }
        }
        return -1;
    }
}
