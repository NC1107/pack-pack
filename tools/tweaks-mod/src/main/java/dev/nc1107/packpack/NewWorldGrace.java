package dev.nc1107.packpack;

import com.mojang.logging.LogUtils;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.tags.DamageTypeTags;
import net.neoforged.bus.api.SubscribeEvent;
import net.neoforged.fml.common.EventBusSubscriber;
import net.neoforged.neoforge.event.entity.living.LivingIncomingDamageEvent;
import org.slf4j.Logger;

import java.util.Set;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;

/**
 * Keeps a player who joins a world before its start sub is built from dying in the open water they spawn in.
 * <p>
 * The datapack builds the start from the tick function once the chunks around spawn are loaded, and puts each new
 * player into the cabin (and tags them {@link #PLACED_TAG}) in the tick that finishes it. A dedicated server is usually
 * idle until a player joins, but a singleplayer world is joined by its own player in the first tick, and a fresh world
 * can be joined the moment it has started: the player stands on the sea floor 190 m down, outside anything Deep Seas
 * counts as dry, and its diver pressure kills an unsuited player at the next pressure check, 0.1 s after they log in.
 * Until the datapack has placed them, nothing that is not a command or the void hurts them.
 */
@EventBusSubscriber(modid = PackPackTweaks.MOD_ID)
public final class NewWorldGrace {
    /** What place_new_player tags a player with; build_worldgen writes the same word. */
    static final String PLACED_TAG = "packpack_started";
    /**
     * Longest a player is covered after they joined, three minutes: far past the seconds a build takes, even with a
     * slow machine generating the chunks, and a limit for a world whose datapack never places anyone.
     */
    static final int MAX_TICKS = 3600;
    private static final Logger LOGGER = LogUtils.getLogger();
    /** The players the grace has been logged for, so a stretch of pressure hits says it once. */
    private static final Set<UUID> LOGGED = ConcurrentHashMap.newKeySet();

    private NewWorldGrace() {
    }

    /**
     * Whether a hit is held off: the player has not been placed yet, is within {@link #MAX_TICKS} of joining, and the
     * hit is one a person can survive. Deep Seas' diver pressure is held off whatever its damage type is tagged, since
     * it kills through invulnerability; a command or the void is not.
     */
    static boolean holdsOff(ResourceLocation damageType, boolean placed, int ticksSinceJoin, boolean bypassesInvulnerability) {
        return !placed && ticksSinceJoin <= MAX_TICKS && (LaunchGrace.isDiverPressure(damageType) || !bypassesInvulnerability);
    }

    @SubscribeEvent
    public static void onDamage(LivingIncomingDamageEvent event) {
        if (!(event.getEntity() instanceof ServerPlayer player)) {
            return;
        }
        ResourceLocation type = event.getSource().typeHolder().unwrapKey().map(key -> key.location()).orElse(null);
        if (type != null && holdsOff(type, player.getTags().contains(PLACED_TAG), player.tickCount,
                event.getSource().is(DamageTypeTags.BYPASSES_INVULNERABILITY))) {
            event.setCanceled(true);
            if (LOGGED.add(player.getUUID())) {
                LOGGER.info("Held off {} damage to {}, who is not placed in the start yet", event.getSource().getMsgId(), player.getGameProfile().getName());
            }
        }
    }
}
