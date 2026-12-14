package dev.nc1107.packpack;

import net.minecraft.core.BlockPos;
import net.minecraft.network.chat.Component;
import net.minecraft.resources.ResourceKey;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.level.Level;
import net.neoforged.bus.api.SubscribeEvent;
import net.neoforged.fml.common.EventBusSubscriber;
import net.neoforged.neoforge.event.entity.EntityTravelToDimensionEvent;
import net.neoforged.neoforge.event.level.BlockEvent;

/**
 * Keeps the Nether and the End shut until chapter 2. Both are reached through portals that this refuses to open and to
 * use, not through the server's allow-nether setting, which a single-player world ignores.
 */
@EventBusSubscriber(modid = PackPackTweaks.MOD_ID)
public final class DimensionGate {
    static final String CLOSED_MESSAGE = "message.packpack_tweaks.dimension_closed";

    private static final double LIGHTER_REACH = 8.0;

    private DimensionGate() {
    }

    /** Whether travel to a dimension is refused: the Nether and the End, in this chapter. */
    static boolean closed(ResourceKey<Level> target) {
        return target.equals(Level.NETHER) || target.equals(Level.END);
    }

    @SubscribeEvent
    public static void onPortalLit(BlockEvent.PortalSpawnEvent event) {
        event.setCanceled(true);
        if (event.getLevel() instanceof Level level) {
            BlockPos at = event.getPos();
            Player lighter = level.getNearestPlayer(at.getX() + 0.5, at.getY() + 0.5, at.getZ() + 0.5, LIGHTER_REACH, false);
            if (lighter instanceof ServerPlayer player) {
                player.displayClientMessage(Component.translatable(CLOSED_MESSAGE), true);
            }
        }
    }

    @SubscribeEvent
    public static void onTravel(EntityTravelToDimensionEvent event) {
        if (!closed(event.getDimension())) {
            return;
        }
        event.setCanceled(true);
        if (event.getEntity() instanceof ServerPlayer player) {
            player.displayClientMessage(Component.translatable(CLOSED_MESSAGE), true);
        }
    }
}
