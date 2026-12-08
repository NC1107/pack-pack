package dev.nc1107.packpack;

import net.minecraft.world.entity.Entity;
import net.minecraft.world.entity.item.ItemEntity;
import net.minecraft.world.entity.player.Player;
import net.neoforged.bus.api.SubscribeEvent;
import net.neoforged.fml.common.EventBusSubscriber;
import net.neoforged.neoforge.event.entity.living.LivingDropsEvent;

/**
 * A landed fish's drops go straight into the diver's inventory: dropped loose under water they float up out of reach of
 * a diver who cannot swim. What does not fit is dropped at the diver's feet.
 */
@EventBusSubscriber(modid = PackPackTweaks.MOD_ID)
public final class HarpoonCatch {
    static final String LANDED_TAG = "packpack_harpooned";

    private HarpoonCatch() {
    }

    static void mark(Entity fish) {
        fish.addTag(LANDED_TAG);
    }

    @SubscribeEvent
    public static void handOver(LivingDropsEvent event) {
        if (!event.getEntity().getTags().contains(LANDED_TAG) || !(event.getSource().getEntity() instanceof Player diver)) {
            return;
        }
        event.getDrops().removeIf(drop -> {
            diver.getInventory().add(drop.getItem());
            if (drop.getItem().isEmpty()) {
                return true;
            }
            atFeet(drop, diver);
            return false;
        });
    }

    private static void atFeet(ItemEntity drop, Player diver) {
        drop.setPos(diver.getX(), diver.getY(), diver.getZ());
        drop.setDeltaMovement(0, 0, 0);
        drop.setNoPickUpDelay();
    }
}
