package dev.nc1107.packpack;

import com.mojang.logging.LogUtils;
import dev.ryanhcode.sable.api.sublevel.ServerSubLevelContainer;
import dev.ryanhcode.sable.api.sublevel.SubLevelContainer;
import dev.ryanhcode.sable.sublevel.ServerSubLevel;
import net.minecraft.core.BlockPos;
import net.minecraft.network.chat.Component;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.neoforged.bus.api.SubscribeEvent;
import net.neoforged.fml.common.EventBusSubscriber;
import net.neoforged.neoforge.event.server.ServerStoppingEvent;
import net.neoforged.neoforge.event.tick.ServerTickEvent;
import org.slf4j.Logger;

import java.util.HashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Queue;
import java.util.UUID;
import java.util.concurrent.ConcurrentLinkedQueue;

/**
 * A ship that hits something hard cracks its own hull where it hit, with Deep Seas' cracks, and what it hit stays as
 * it was. Sable reports the hits inside its physics step ({@link ContactLog}), where the world must not be changed,
 * so they wait here for the end of the server tick.
 */
@EventBusSubscriber(modid = PackPackTweaks.MOD_ID)
public final class RamDamage {
    private static final Logger LOGGER = LogUtils.getLogger();

    private record Hit(ServerLevel level, UUID ship, BlockPos cell, double speed) {
    }

    private static final Queue<Hit> HEARD = new ConcurrentLinkedQueue<>();
    private static final Map<UUID, Long> LAST_RAM = new HashMap<>();

    private RamDamage() {
    }

    /** From the physics step: a hit on a ship's block. Only hits fast enough to crack anything are kept. */
    static void heard(ServerLevel level, UUID ship, BlockPos cell, double speed) {
        if (RamRule.cellsCracked(speed) > 0) {
            HEARD.add(new Hit(level, ship, cell.immutable(), Math.abs(speed)));
        }
    }

    @SubscribeEvent
    public static void onTick(ServerTickEvent.Post event) {
        if (HEARD.isEmpty()) {
            return;
        }
        Map<UUID, Hit> hardest = new HashMap<>();
        for (Hit hit = HEARD.poll(); hit != null; hit = HEARD.poll()) {
            hardest.merge(hit.ship(), hit, (a, b) -> b.speed() > a.speed() ? b : a);
        }
        for (Hit hit : hardest.values()) {
            long now = hit.level().getGameTime();
            Long last = LAST_RAM.get(hit.ship());
            if (last != null && RamRule.coolingDown(last, now)) {
                continue;
            }
            LAST_RAM.put(hit.ship(), now);
            ram(hit);
        }
    }

    private static void ram(Hit hit) {
        ServerLevel level = hit.level();
        List<BlockPos> cells = RamRule.impactCells(hit.cell(), RamRule.cellsCracked(hit.speed()),
                pos -> DeepSeas.outerHull(level, hit.ship(), pos));
        int cracked = 0;
        int gaveWay = 0;
        for (BlockPos cell : cells) {
            if (RamRule.givesWay(DeepSeas.crackLevel(hit.ship(), cell))) {
                gaveWay += DeepSeas.giveWay(level, hit.ship(), cell) ? 1 : 0;
            } else {
                cracked += DeepSeas.impact(level, hit.ship(), cell) ? 1 : 0;
            }
        }
        LOGGER.info("Ram: ship {} hit at {} m/s at {}: {} hull block(s) cracked, {} gave way", hit.ship(),
                String.format(Locale.ROOT, "%.2f", hit.speed()), hit.cell().toShortString(), cracked, gaveWay);
        if (cracked + gaveWay > 0) {
            tellCrew(level, hit.ship(), gaveWay > 0
                    ? Component.translatable("message.packpack_tweaks.ram.gave_way")
                    : Component.translatable("message.packpack_tweaks.ram.cracked"));
        }
    }

    private static void tellCrew(ServerLevel level, UUID id, Component message) {
        ServerSubLevelContainer container = SubLevelContainer.getContainer(level);
        if (container != null && container.getSubLevel(id) instanceof ServerSubLevel ship) {
            for (ServerPlayer player : level.players()) {
                if (LaunchGuard.aboard(ship, player)) {
                    player.displayClientMessage(message, true);
                }
            }
        }
    }

    @SubscribeEvent
    public static void onServerStopping(ServerStoppingEvent event) {
        HEARD.clear();
        LAST_RAM.clear();
    }
}
