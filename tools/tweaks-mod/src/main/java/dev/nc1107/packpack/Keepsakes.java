package dev.nc1107.packpack;

import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.world.entity.item.ItemEntity;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.level.levelgen.Heightmap;
import net.neoforged.bus.api.SubscribeEvent;
import net.neoforged.fml.common.EventBusSubscriber;
import net.neoforged.neoforge.event.entity.EntityJoinLevelEvent;
import net.neoforged.neoforge.event.tick.EntityTickEvent;

import java.util.Set;

/**
 * The relic parts the voyage cannot go on without and the world holds one of: the thruster, the battery, the computer, the
 * helm, the shaft seal and the keycard. A dropped one never despawns, fire, lava and cactus cannot hurt it, and one that
 * falls out of the world is put back on the floor, so losing one before the launch is never the end of a world.
 */
@EventBusSubscriber(modid = PackPackTweaks.MOD_ID)
public final class Keepsakes {
    private static final Set<String> PARTS = Set.of("relic_thruster", "relic_battery", "relic_computer", "relic_helm",
            "relic_shaft_seal", "council_keycard");
    private static final int VOID_CHECK_TICKS = 20;

    private Keepsakes() {
    }

    static boolean isKeepsake(ResourceLocation item) {
        return item.getNamespace().equals(PackPackTweaks.MOD_ID) && PARTS.contains(item.getPath());
    }

    private static boolean isKeepsake(ItemStack stack) {
        return !stack.isEmpty() && isKeepsake(BuiltInRegistries.ITEM.getKey(stack.getItem()));
    }

    @SubscribeEvent
    public static void onJoin(EntityJoinLevelEvent event) {
        if (event.getEntity() instanceof ItemEntity item && isKeepsake(item.getItem())) {
            item.setUnlimitedLifetime();
            item.setInvulnerable(true);
        }
    }

    @SubscribeEvent
    public static void onTick(EntityTickEvent.Post event) {
        if (!(event.getEntity() instanceof ItemEntity item) || item.level().isClientSide || item.tickCount % VOID_CHECK_TICKS != 0
                || item.getY() >= item.level().getMinBuildHeight() || !isKeepsake(item.getItem())) {
            return;
        }
        int floor = item.level().getHeight(Heightmap.Types.OCEAN_FLOOR, item.getBlockX(), item.getBlockZ());
        item.setDeltaMovement(0, 0, 0);
        item.teleportTo(item.getX(), floor + 1, item.getZ());
    }
}
