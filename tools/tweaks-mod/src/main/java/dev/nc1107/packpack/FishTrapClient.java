package dev.nc1107.packpack;

import net.neoforged.api.distmarker.Dist;
import net.neoforged.bus.api.SubscribeEvent;
import net.neoforged.fml.common.EventBusSubscriber;
import net.neoforged.neoforge.client.event.RegisterMenuScreensEvent;

/** The trap's menu is a chest menu, so it is drawn with the chest's own screen and a hint over the bait slot. */
@EventBusSubscriber(modid = PackPackTweaks.MOD_ID, value = Dist.CLIENT)
public final class FishTrapClient {
    private FishTrapClient() {
    }

    @SubscribeEvent
    public static void screens(RegisterMenuScreensEvent event) {
        event.register(FishTrap.MENU.get(), FishTrapScreen::new);
    }
}
