package dev.nc1107.packpack;

import net.minecraft.world.Container;
import net.minecraft.world.SimpleContainer;
import net.minecraft.world.entity.player.Inventory;
import net.minecraft.world.inventory.ChestMenu;
import net.minecraft.world.inventory.Slot;
import net.minecraft.world.item.ItemStack;

/**
 * A one row chest screen. Only the bait slot takes anything, and only bait: the rule is by slot number, not by the
 * trap, so the client's copy of the menu (a plain container) refuses the same items the server does.
 */
public final class FishTrapMenu extends ChestMenu {
    FishTrapMenu(int id, Inventory inventory, Container trap) {
        super(FishTrap.MENU.get(), id, inventory, trap, 1);
    }

    static FishTrapMenu client(int id, Inventory inventory) {
        return new FishTrapMenu(id, inventory, new SimpleContainer(FishTrapRule.SLOTS));
    }

    /** Called by the superclass constructor, before this class has any state: the trap's slots are the ones not in the player's inventory. */
    @Override
    protected Slot addSlot(Slot slot) {
        return super.addSlot(slot.container instanceof Inventory ? slot : new TrapSlot(slot));
    }

    private static final class TrapSlot extends Slot {
        TrapSlot(Slot plain) {
            super(plain.container, plain.getContainerSlot(), plain.x, plain.y);
        }

        @Override
        public boolean mayPlace(ItemStack stack) {
            return getContainerSlot() == FishTrapRule.BAIT_SLOT && FishTrap.isBait(stack);
        }
    }
}
