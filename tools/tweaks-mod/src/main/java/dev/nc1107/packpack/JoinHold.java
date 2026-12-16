package dev.nc1107.packpack;

import com.mojang.logging.LogUtils;
import net.minecraft.client.Minecraft;
import net.minecraft.client.multiplayer.ClientLevel;
import net.minecraft.client.player.LocalPlayer;
import net.neoforged.api.distmarker.Dist;
import net.neoforged.bus.api.SubscribeEvent;
import net.neoforged.fml.common.EventBusSubscriber;
import net.neoforged.neoforge.client.event.ClientPlayerNetworkEvent;
import org.slf4j.Logger;

/**
 * Keeps the loading screen up after a login until the sea round the player is drawn. Vanilla lets go as soon as the one
 * section the player stands in is, which showed a finished cabin in an empty sea that filled in over the next seconds.
 * Only a login is held, not a respawn. The server does not wait meanwhile, so a hit ends the hold at once.
 */
@EventBusSubscriber(modid = PackPackTweaks.MOD_ID, value = Dist.CLIENT)
public final class JoinHold {
    /** As far as the water lets a player see from the cabin. */
    private static final int SEEN_CHUNKS = 6;
    /** The longest a login is held beyond vanilla's own wait, for a server that is slow to send. */
    static final int MAX_TICKS = 10 * 20;
    /** The times place_new_player gives its welcome title: it starts over until the player can see it. */
    private static final int TITLE_FADE_IN = 10;
    private static final int TITLE_STAY = 100;
    private static final int TITLE_FADE_OUT = 20;

    private static final Logger LOGGER = LogUtils.getLogger();
    private static boolean holding;
    private static int held;

    private JoinHold() {
    }

    @SubscribeEvent
    public static void onLogin(ClientPlayerNetworkEvent.LoggingIn event) {
        holding = true;
        held = 0;
    }

    /** Asked every tick the loading screen is up, once vanilla would close it. */
    public static boolean keepsScreen(LocalPlayer player, ClientLevel level) {
        if (!holding) {
            return false;
        }
        Minecraft.getInstance().gui.setTimes(TITLE_FADE_IN, TITLE_STAY, TITLE_FADE_OUT);
        boolean drawn = isDrawn(player, level);
        holding = keepsHolding(held++, player.hurtTime > 0 || !player.isAlive(), drawn);
        if (!holding) {
            LOGGER.info("The loading screen stayed {} ticks for the sea round the player, {}", held - 1, drawn ? "drawn" : "not all drawn");
        }
        return holding;
    }

    static boolean keepsHolding(int ticksHeld, boolean hurt, boolean drawn) {
        return !hurt && !drawn && ticksHeld < MAX_TICKS;
    }

    private static boolean isDrawn(LocalPlayer player, ClientLevel level) {
        Minecraft minecraft = Minecraft.getInstance();
        int reach = Math.min(SEEN_CHUNKS, minecraft.options.getEffectiveRenderDistance() - 1);
        for (int dx = -reach; dx <= reach; dx++) {
            for (int dz = -reach; dz <= reach; dz++) {
                if (!level.getChunkSource().hasChunk(player.chunkPosition().x + dx, player.chunkPosition().z + dz)) {
                    return false;
                }
            }
        }
        return minecraft.levelRenderer.hasRenderedAllSections();
    }
}
