package dev.nc1107.packpack;

import com.mojang.brigadier.context.CommandContext;
import net.minecraft.commands.CommandSourceStack;
import net.minecraft.commands.Commands;
import net.minecraft.core.BlockPos;
import net.minecraft.network.chat.Component;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.item.ItemStack;
import net.neoforged.bus.api.SubscribeEvent;
import net.neoforged.fml.common.EventBusSubscriber;
import net.neoforged.neoforge.event.RegisterCommandsEvent;

import java.util.List;

/**
 * "/packpack sub ready [thruster|battery|screw|keycard]" for testers, at op level 2 and from anywhere in the world: makes
 * the start sub launch-ready the way a player would, without the walk. With no argument it seats and powers the relic
 * thruster, repairs and powers the battery and mounts the nine propellers of the screw; "keycard" does all of that and
 * hands the council keycard to the player who ran it; a part's name does only that part. The cells are the generated
 * functions packpack:sub_ready_*, anchored on the start's origin like the build. It refuses once the sub has launched,
 * since her blocks then live in a plot and the cradle's spot is open water.
 */
@EventBusSubscriber(modid = PackPackTweaks.MOD_ID)
public final class SubReady {
    private static final List<String> PARTS = List.of("thruster", "battery", "screw");

    private SubReady() {
    }

    @SubscribeEvent
    public static void onCommands(RegisterCommandsEvent event) {
        var ready = Commands.literal("ready").executes(c -> ready(c, PARTS, false))
                .then(Commands.literal("keycard").executes(c -> ready(c, PARTS, true)));
        for (String part : PARTS) {
            ready.then(Commands.literal(part).executes(c -> ready(c, List.of(part), false)));
        }
        event.getDispatcher().register(Commands.literal("packpack").requires(source -> source.hasPermission(2))
                .then(Commands.literal("sub").then(ready)));
    }

    private static int ready(CommandContext<CommandSourceStack> context, List<String> parts, boolean keycard) {
        CommandSourceStack source = context.getSource();
        var server = source.getServer();
        if (StartStorage.read(server).isEmpty()) {
            source.sendFailure(Component.literal("the start sub is not built in this world"));
            return 0;
        }
        if (server.getCommandStorage().get(StartStorage.ID).contains(LaunchedSub.KEY)) {
            source.sendFailure(Component.literal("the start sub has already launched"));
            return 0;
        }
        ServerPlayer player = source.getPlayer();
        if (keycard && player == null) {
            source.sendFailure(Component.literal("only a player can be handed the keycard"));
            return 0;
        }
        ServerLevel level = server.overworld();
        BlockPos origin = StartStorage.origin(level);
        CommandSourceStack at = server.createCommandSourceStack().withLevel(level).withPosition(origin.getCenter())
                .withSuppressedOutput().withPermission(4);
        for (String part : parts) {
            var function = server.getFunctions().get(ResourceLocation.fromNamespaceAndPath("packpack", "sub_ready_" + part));
            if (function.isEmpty()) {
                source.sendFailure(Component.literal("the datapack has no sub_ready_" + part));
                return 0;
            }
            server.getFunctions().execute(function.get(), at);
        }
        if (keycard) {
            ItemStack card = new ItemStack(RelicSystems.KEYCARD.get());
            if (!player.getInventory().add(card)) {
                player.drop(card, false);
            }
        }
        source.sendSuccess(() -> Component.literal("the start sub is launch-ready: " + String.join(", ", parts)
                + (keycard ? ", keycard given" : "")), false);
        return 1;
    }
}
