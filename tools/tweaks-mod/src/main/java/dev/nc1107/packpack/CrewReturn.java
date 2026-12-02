package dev.nc1107.packpack;

import dev.ryanhcode.sable.Sable;
import dev.ryanhcode.sable.api.sublevel.ServerSubLevelContainer;
import dev.ryanhcode.sable.api.sublevel.SubLevelContainer;
import dev.ryanhcode.sable.mixinterface.entity.entity_sublevel_collision.EntityMovementExtension;
import dev.ryanhcode.sable.mixinterface.player_freezing.PlayerFreezeExtension;
import dev.ryanhcode.sable.sublevel.ServerSubLevel;
import net.minecraft.resources.ResourceKey;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.server.MinecraftServer;
import net.minecraft.server.level.ServerPlayer;
import net.neoforged.bus.api.SubscribeEvent;
import net.neoforged.fml.common.EventBusSubscriber;
import net.neoforged.neoforge.event.entity.living.LivingIncomingDamageEvent;
import net.neoforged.neoforge.event.entity.player.PlayerEvent;
import net.neoforged.neoforge.event.tick.ServerTickEvent;

import java.util.Map;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;

/**
 * Keeps a player who logs in aboard a moving ship with it until their client has the ship.
 * <p>
 * A player who logs out aboard a ship comes back frozen to it: Sable puts them at their place in the ship once the
 * ship has loaded and, from then on, moves them with it by tracking it. The client, frozen until it has the ship
 * itself, sends the position it was given at login, in world coordinates, and Sable takes a position outside the plot
 * for a player who is on no ship, so the tracking is dropped after a few ticks. With the sub under way the player then
 * stands still in the water while the hull leaves them: seven blocks behind it after two seconds, wet and not counted
 * as sealed by Deep Seas, until the client has the ship and puts them back. This ties them to the ship again at the
 * start of every tick of that time, which Sable then handles as it does for any player on a ship, and holds Deep Seas'
 * diver pressure off them for that time, since the client can still put them outside the hull for a moment.
 */
@EventBusSubscriber(modid = PackPackTweaks.MOD_ID)
public final class CrewReturn {
    private static final Map<UUID, Return> RETURNING = new ConcurrentHashMap<>();

    private record Return(UUID ship, long since) {
    }

    private CrewReturn() {
    }

    @SubscribeEvent
    public static void onLogin(PlayerEvent.PlayerLoggedInEvent event) {
        if (event.getEntity() instanceof ServerPlayer player && (Object) player instanceof PlayerFreezeExtension frozen) {
            UUID ship = frozen.sable$getFrozenToSubLevel();
            if (ship != null) {
                RETURNING.put(player.getUUID(), new Return(ship, player.serverLevel().getGameTime()));
            }
        }
    }

    @SubscribeEvent
    public static void onDamage(LivingIncomingDamageEvent event) {
        if (RETURNING.isEmpty() || !(event.getEntity() instanceof ServerPlayer player)) {
            return;
        }
        Return back = RETURNING.get(player.getUUID());
        ResourceLocation type = event.getSource().typeHolder().unwrapKey().map(ResourceKey::location).orElse(null);
        if (back != null && type != null && ReturnWindow.holdsOffPressure(player.serverLevel().getGameTime() - back.since(),
                LaunchGrace.isDiverPressure(type))) {
            event.setCanceled(true);
        }
    }

    @SubscribeEvent
    public static void onLogout(PlayerEvent.PlayerLoggedOutEvent event) {
        RETURNING.remove(event.getEntity().getUUID());
    }

    /** Before anything in the tick: the players tick after this, and Sable carries a tracked player at the start of theirs. */
    @SubscribeEvent
    public static void onTickStart(ServerTickEvent.Pre event) {
        if (RETURNING.isEmpty()) {
            return;
        }
        MinecraftServer server = event.getServer();
        for (Map.Entry<UUID, Return> entry : RETURNING.entrySet()) {
            ServerPlayer player = server.getPlayerList().getPlayer(entry.getKey());
            if (player == null) {
                RETURNING.remove(entry.getKey());
                continue;
            }
            long age = player.serverLevel().getGameTime() - entry.getValue().since();
            if (age > ReturnWindow.MAX_AGE_TICKS) {
                RETURNING.remove(entry.getKey());
                continue;
            }
            ServerSubLevelContainer container = SubLevelContainer.getContainer(player.serverLevel());
            ServerSubLevel ship = container == null ? null : (ServerSubLevel) container.getSubLevel(entry.getValue().ship());
            boolean tracked = ship != null && Sable.HELPER.getTrackingSubLevel(player) == ship;
            if (ReturnWindow.tie(age, ship != null, ship != null && LaunchGuard.aboard(ship, player), tracked)) {
                ((EntityMovementExtension) player).sable$setTrackingSubLevel(ship);
            }
        }
    }
}
