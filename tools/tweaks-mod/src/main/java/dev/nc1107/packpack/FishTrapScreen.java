package dev.nc1107.packpack;

import net.minecraft.client.gui.GuiGraphics;
import net.minecraft.client.gui.screens.inventory.ContainerScreen;
import net.minecraft.network.chat.Component;
import net.minecraft.world.entity.player.Inventory;
import net.minecraft.world.inventory.ChestMenu;

/** The chest screen, plus a hint over the empty bait slot: nothing else in the menu says what the first slot is for. */
final class FishTrapScreen extends ContainerScreen {
    private static final Component BAIT_HINT = Component.translatable("container.packpack_tweaks.fish_trap.bait");

    FishTrapScreen(ChestMenu menu, Inventory inventory, Component title) {
        super(menu, inventory, title);
    }

    @Override
    protected void renderTooltip(GuiGraphics graphics, int mouseX, int mouseY) {
        if (menu.getCarried().isEmpty() && hoveringEmptyBaitSlot()) {
            graphics.renderTooltip(font, BAIT_HINT, mouseX, mouseY);
            return;
        }
        super.renderTooltip(graphics, mouseX, mouseY);
    }

    private boolean hoveringEmptyBaitSlot() {
        return hoveredSlot != null && !hoveredSlot.hasItem() && !(hoveredSlot.container instanceof Inventory)
                && hoveredSlot.getContainerSlot() == FishTrapRule.BAIT_SLOT;
    }
}
