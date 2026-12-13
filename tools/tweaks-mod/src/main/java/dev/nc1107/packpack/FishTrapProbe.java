package dev.nc1107.packpack;

import com.mojang.brigadier.arguments.IntegerArgumentType;
import com.mojang.brigadier.context.CommandContext;
import net.minecraft.commands.CommandSourceStack;
import net.minecraft.commands.Commands;
import net.minecraft.network.chat.Component;
import net.neoforged.bus.api.SubscribeEvent;
import net.neoforged.fml.common.EventBusSubscriber;
import net.neoforged.neoforge.event.RegisterCommandsEvent;

/**
 * Test only, op level 4: "/packpack probe fishtrap interval &lt;ticks&gt;" sets the ticks between a trap's attempts
 * (0 puts the real 600 back), so an end to end run waits seconds and not minutes. The chances stay the real ones.
 */
@EventBusSubscriber(modid = PackPackTweaks.MOD_ID)
public final class FishTrapProbe {
    private FishTrapProbe() {
    }

    @SubscribeEvent
    public static void register(RegisterCommandsEvent event) {
        if (!Boolean.getBoolean(LaunchProbe.PROPERTY)) {
            return;
        }
        event.getDispatcher().register(Commands.literal("packpack").requires(source -> source.hasPermission(2))
                .then(Commands.literal("probe").requires(source -> source.hasPermission(4))
                        .then(Commands.literal("fishtrap")
                                .then(Commands.literal("interval")
                                        .then(Commands.argument("ticks", IntegerArgumentType.integer(0, 100000))
                                                .executes(FishTrapProbe::interval))))));
    }

    private static int interval(CommandContext<CommandSourceStack> context) {
        int ticks = IntegerArgumentType.getInteger(context, "ticks");
        FishTrapBlockEntity.overrideAttemptTicks(ticks);
        context.getSource().sendSuccess(() -> Component.literal("fish trap attempts every " + (ticks > 0 ? ticks : FishTrapRule.ATTEMPT_TICKS) + " ticks"), false);
        return 1;
    }
}
