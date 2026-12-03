package dev.nc1107.packpack;

import com.mojang.logging.LogUtils;
import net.minecraft.commands.CommandSourceStack;
import net.minecraft.commands.Commands;
import net.minecraft.network.chat.Component;
import net.minecraft.server.level.ServerPlayer;
import net.neoforged.bus.api.EventPriority;
import net.neoforged.bus.api.SubscribeEvent;
import net.neoforged.fml.common.EventBusSubscriber;
import net.neoforged.neoforge.event.CommandEvent;
import net.neoforged.neoforge.event.RegisterCommandsEvent;
import org.slf4j.Logger;

/**
 * Test only: the fair-mode command block of the agent play harness. {@code /packpack agent fair on|off} switches it; while
 * it is on, every command a player carrying the scoreboard tag {@code packpack_agent} sends is cancelled before it runs and
 * recorded as one PPFAIR line (see {@link FairMode}), so an agent that plays "fair" can do only what the keys and the
 * screen let it. RCON and the console have no player as their source and are never blocked.
 * <p>
 * Registered only when the agent rescue is on ({@code -Dpackpack.agentRescue=true}), like the other agent commands.
 */
@EventBusSubscriber(modid = PackPackTweaks.MOD_ID)
public final class AgentFair {
    private static final Logger LOGGER = LogUtils.getLogger();

    private static volatile boolean fair;

    private AgentFair() {
    }

    static boolean on() {
        return fair;
    }

    @SubscribeEvent
    public static void register(RegisterCommandsEvent event) {
        if (!AgentRescue.enabled()) {
            return;
        }
        event.getDispatcher().register(Commands.literal("packpack").requires(source -> source.hasPermission(2))
                .then(Commands.literal("agent").requires(source -> source.hasPermission(4))
                        .then(Commands.literal("fair")
                                .then(Commands.literal("on").executes(c -> set(c.getSource(), true)))
                                .then(Commands.literal("off").executes(c -> set(c.getSource(), false))))));
    }

    private static int set(CommandSourceStack source, boolean next) {
        fair = next;
        source.sendSuccess(() -> Component.literal("agent fair " + (next ? "on" : "off")), false);
        return 1;
    }

    @SubscribeEvent(priority = EventPriority.HIGHEST)
    public static void onCommand(CommandEvent event) {
        if (!AgentRescue.enabled()) {
            return;
        }
        CommandSourceStack source = event.getParseResults().getContext().getSource();
        ServerPlayer player = source.getEntity() instanceof ServerPlayer sender ? sender : null;
        if (!FairMode.blocks(fair, player != null, player != null && player.getTags().contains(RescueSwitch.TAG))) {
            return;
        }
        event.setCanceled(true);
        LOGGER.info(FairMode.line(source.getServer().getTickCount(), player.getGameProfile().getName(), event.getParseResults().getReader().getString()));
    }
}
