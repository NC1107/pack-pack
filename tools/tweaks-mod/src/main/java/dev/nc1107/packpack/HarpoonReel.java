package dev.nc1107.packpack;

import net.minecraft.world.entity.player.Player;
import net.neoforged.api.distmarker.Dist;
import net.neoforged.bus.api.EventPriority;
import net.neoforged.bus.api.SubscribeEvent;
import net.neoforged.fml.common.EventBusSubscriber;
import net.neoforged.neoforge.event.tick.EntityTickEvent;

/**
 * Moves a diver whose harpoon holds a block ({@link HarpoonLine.Phase#REELING}). A player's own client decides how they
 * move, so the pull is applied there, after Create's heavy boots have had their say on the same tick.
 */
@EventBusSubscriber(modid = PackPackTweaks.MOD_ID, value = Dist.CLIENT)
public final class HarpoonReel {
    private HarpoonReel() {
    }

    @SubscribeEvent(priority = EventPriority.LOWEST)
    public static void onTick(EntityTickEvent.Pre event) {
        if (!(event.getEntity() instanceof Player player) || !player.isLocalPlayer() || !player.isHolding(Harpoon.GUN.get())) {
            return;
        }
        HarpoonBolt bolt = HarpoonBolt.outstanding(player);
        if (bolt != null && bolt.phase() == HarpoonLine.Phase.REELING) {
            player.setDeltaMovement(HarpoonLine.reelMotion(player.getDeltaMovement(), player.getBoundingBox().getCenter(), bolt.position()));
            player.resetFallDistance();
        }
    }
}
