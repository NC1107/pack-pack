package dev.nc1107.packpack;

import java.util.List;
import java.util.Optional;
import net.minecraft.client.gui.components.AbstractWidget;
import net.minecraft.client.gui.components.events.GuiEventListener;
import net.minecraft.client.gui.screens.TitleScreen;
import net.minecraft.network.chat.contents.TranslatableContents;
import net.neoforged.api.distmarker.Dist;
import net.neoforged.bus.api.EventPriority;
import net.neoforged.bus.api.SubscribeEvent;
import net.neoforged.fml.common.EventBusSubscriber;
import net.neoforged.neoforge.client.event.ScreenEvent;

/** Takes "Minecraft Realms" off the title screen and closes the gap it leaves (see TitleMenu). */
@EventBusSubscriber(modid = PackPackTweaks.MOD_ID, value = Dist.CLIENT)
public final class TitleMenuClient {

    private TitleMenuClient() {
    }

    /** Lowest priority, so the icon buttons other mods add in their own Init.Post are already there to move. */
    @SubscribeEvent(priority = EventPriority.LOWEST)
    public static void init(ScreenEvent.Init.Post event) {
        if (!(event.getScreen() instanceof TitleScreen)) {
            return;
        }
        Optional<AbstractWidget> realms = byKey(event.getListenersList(), TitleMenu.REALMS_KEY);
        if (realms.isEmpty()) {
            return;
        }
        int realmsTop = realms.get().getY();
        int optionsTop = byKey(event.getListenersList(), TitleMenu.OPTIONS_KEY)
            .map(AbstractWidget::getY)
            .orElse(realmsTop + 2 * TitleMenu.ROW);
        event.removeListener(realms.get());
        for (GuiEventListener listener : List.copyOf(event.getListenersList())) {
            if (listener instanceof AbstractWidget widget) {
                widget.setY(TitleMenu.raised(widget.getY(), realmsTop, optionsTop));
            }
        }
    }

    private static Optional<AbstractWidget> byKey(List<GuiEventListener> widgets, String key) {
        return widgets.stream()
            .filter(AbstractWidget.class::isInstance)
            .map(AbstractWidget.class::cast)
            .filter(widget -> widget.getMessage().getContents() instanceof TranslatableContents contents
                && contents.getKey().equals(key))
            .findFirst();
    }
}
