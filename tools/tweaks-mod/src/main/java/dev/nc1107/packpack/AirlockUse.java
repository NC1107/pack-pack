package dev.nc1107.packpack;

import net.neoforged.bus.api.SubscribeEvent;
import net.neoforged.fml.common.EventBusSubscriber;
import net.neoforged.neoforge.common.util.TriState;
import net.neoforged.neoforge.event.entity.player.PlayerInteractEvent;

/**
 * Makes a click on the council airlock reach the door whatever the player holds and however they stand.
 * Vanilla skips a block's use for a sneaking player holding anything (unless every held item says otherwise),
 * and lets the held item's own use act first. Either would shut the door on a player with the card in the
 * off hand, or leaving the dome with a tool in hand.
 */
@EventBusSubscriber(modid = PackPackTweaks.MOD_ID)
public final class AirlockUse {
    private AirlockUse() {
    }

    @SubscribeEvent
    public static void onRightClickBlock(PlayerInteractEvent.RightClickBlock event) {
        if (event.getLevel().getBlockState(event.getPos()).is(DomeAirlock.DOOR.get())) {
            event.setUseBlock(TriState.TRUE);
            event.setUseItem(TriState.FALSE);
        }
    }
}
