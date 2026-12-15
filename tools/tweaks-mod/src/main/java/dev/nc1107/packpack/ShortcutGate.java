package dev.nc1107.packpack;

import java.util.List;
import java.util.Set;

import com.mojang.brigadier.context.ParsedCommandNode;
import net.minecraft.commands.CommandSourceStack;
import net.minecraft.network.chat.Component;
import net.minecraft.server.level.ServerPlayer;
import net.neoforged.bus.api.SubscribeEvent;
import net.neoforged.fml.common.EventBusSubscriber;
import net.neoforged.neoforge.event.CommandEvent;

/**
 * Answers WarpUtils' teleport commands with a line of our own. WarpUtils is configured to refuse them all, but its refusal for
 * /tpa, /tpr and /back is a translation key its language file has no text for, so a player would read "feature.back.disabled".
 */
@EventBusSubscriber(modid = PackPackTweaks.MOD_ID)
public final class ShortcutGate {
    static final String CLOSED_MESSAGE = "message.packpack_tweaks.shortcut_closed";
    static final Set<String> SHUT = Set.of(
            "home", "homes", "sethome", "delhome", "renamehome", "setdefaulthome",
            "tpa", "tpaccept", "tpdeny", "tpcancel", "tpas", "tpr", "back",
            "warp", "warps", "setwarp", "delwarp", "renamewarp");

    private ShortcutGate() {
    }

    static boolean shut(List<String> rootNames) {
        return !rootNames.isEmpty() && SHUT.contains(rootNames.get(0));
    }

    @SubscribeEvent
    public static void onCommand(CommandEvent event) {
        CommandSourceStack source = event.getParseResults().getContext().getSource();
        if (!(source.getEntity() instanceof ServerPlayer player)) {
            return;
        }
        List<String> names = event.getParseResults().getContext().getNodes().stream().map(ParsedCommandNode::getNode)
                .map(node -> node.getName()).toList();
        if (shut(names)) {
            event.setCanceled(true);
            player.displayClientMessage(Component.translatable(CLOSED_MESSAGE), true);
        }
    }
}
