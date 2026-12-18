package dev.nc1107.packpack;

import com.mojang.logging.LogUtils;
import dev.ryanhcode.sable.Sable;
import dev.ryanhcode.sable.sublevel.ServerSubLevel;
import net.minecraft.network.chat.Component;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.entity.player.Player;
import net.neoforged.bus.api.EventPriority;
import net.neoforged.bus.api.SubscribeEvent;
import net.neoforged.fml.common.EventBusSubscriber;
import net.neoforged.neoforge.event.level.BlockEvent;
import org.slf4j.Logger;

/**
 * Holds back a survival player's cut through a ship's hull that would open a sealed compartment to the sea at depth
 * ({@link HullCut}), and tells them how to do it safely. It runs ahead of Deep Seas' own break handler, which wrecks a
 * sub outright when an outer plate goes at high pressure, so a refused cut never reaches it. Creative players are left
 * alone, as Deep Seas leaves them.
 *
 * <p>When Deep Seas is installed but its compartments cannot be read, every survival cut on a ship is refused: a Deep
 * Seas that moved its methods is a build the e2e scenario sub.hull_cut fails, and in a world meanwhile a refused break
 * costs a player a moment while a wrong guess costs the sub and everything aboard.
 */
@EventBusSubscriber(modid = PackPackTweaks.MOD_ID)
public final class HullCutGuard {
    private static final Logger LOGGER = LogUtils.getLogger();
    static final String SEA_MESSAGE = "message.packpack_tweaks.hull_cut.sea";
    static final String UNREADABLE_MESSAGE = "message.packpack_tweaks.hull_cut.unreadable";
    private static boolean warned;

    private HullCutGuard() {
    }

    @SubscribeEvent(priority = EventPriority.HIGHEST)
    public static void onBreak(BlockEvent.BreakEvent event) {
        Player player = event.getPlayer();
        if (!(event.getLevel() instanceof ServerLevel level) || player == null || player.isCreative() || player.isSpectator()
                || !DeepSeas.present() || !(Sable.HELPER.getContaining(level, event.getPos()) instanceof ServerSubLevel ship)) {
            return;
        }
        HullCut.Verdict verdict = verdict(ship, event);
        if (!verdict.cut().refused()) {
            return;
        }
        event.setCanceled(true);
        LOGGER.info("Hull cut refused: ship {} cell {} {} at {} m", ship.getUniqueId(), event.getPos().toShortString(),
                verdict.cut(), verdict.depth());
        Component message = verdict.cut() == HullCut.Cut.FLOODS
                ? Component.translatable(SEA_MESSAGE, verdict.depth())
                : Component.translatable(UNREADABLE_MESSAGE);
        player.displayClientMessage(message, true);
    }

    private static HullCut.Verdict verdict(ServerSubLevel ship, BlockEvent.BreakEvent event) {
        try {
            return DeepSeas.cut(ship, event.getPos());
        } catch (ReflectiveOperationException | RuntimeException | LinkageError e) {
            if (!warned) {
                warned = true;
                LOGGER.warn("Deep Seas' compartments are unreadable, so survival cuts on ships are refused", e);
            }
            return HullCut.Verdict.UNREADABLE;
        }
    }
}
