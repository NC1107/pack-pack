package dev.nc1107.packpack;

import com.mojang.brigadier.arguments.BoolArgumentType;
import net.minecraft.commands.CommandSourceStack;
import net.minecraft.commands.Commands;
import net.minecraft.commands.arguments.coordinates.BlockPosArgument;
import net.minecraft.core.BlockPos;
import net.minecraft.network.chat.Component;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.level.block.DoorBlock;
import net.minecraft.world.level.block.state.BlockState;
import net.neoforged.bus.api.SubscribeEvent;
import net.neoforged.fml.common.EventBusSubscriber;
import net.neoforged.neoforge.event.RegisterCommandsEvent;

/**
 * Test only, op level 4: "/packpack probe door &lt;pos&gt; &lt;open&gt;" opens or shuts the door at pos the way a
 * player's click does, both halves in one go. A setblock cannot: it fits the new half to the other one first, which
 * shuts it again, and clearing the other half first would leave a hole in the hull for a tick.
 */
@EventBusSubscriber(modid = PackPackTweaks.MOD_ID)
public final class DoorProbe {

    private DoorProbe() {
    }

    @SubscribeEvent
    public static void register(RegisterCommandsEvent event) {
        if (!Boolean.getBoolean(LaunchProbe.PROPERTY)) {
            return;
        }
        event.getDispatcher().register(Commands.literal("packpack").requires(source -> source.hasPermission(2))
                .then(Commands.literal("probe").requires(source -> source.hasPermission(4))
                        .then(Commands.literal("door").then(Commands.argument("pos", BlockPosArgument.blockPos())
                                .then(Commands.argument("open", BoolArgumentType.bool()).executes(c -> set(c.getSource(),
                                        BlockPosArgument.getLoadedBlockPos(c, "pos"), BoolArgumentType.getBool(c, "open"))))))));
    }

    private static int set(CommandSourceStack source, BlockPos pos, boolean open) {
        ServerLevel level = source.getLevel();
        BlockState state = level.getBlockState(pos);
        if (!(state.getBlock() instanceof DoorBlock door)) {
            source.sendFailure(Component.literal("no door at " + pos.toShortString() + ": " + state));
            return 0;
        }
        door.setOpen(null, level, state, pos, open);
        boolean now = level.getBlockState(pos).getValue(DoorBlock.OPEN);
        source.sendSuccess(() -> Component.literal("door at " + pos.toShortString() + " open=" + now), false);
        return now == open ? 1 : 0;
    }
}
