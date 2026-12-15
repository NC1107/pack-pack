package dev.nc1107.packpack;

import com.mojang.brigadier.arguments.IntegerArgumentType;
import dev.ryanhcode.sable.sublevel.ServerSubLevel;
import net.minecraft.commands.CommandSourceStack;
import net.minecraft.commands.Commands;
import net.minecraft.commands.arguments.coordinates.BlockPosArgument;
import net.minecraft.core.BlockPos;
import net.minecraft.network.chat.Component;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.InteractionResult;
import net.minecraft.world.level.block.entity.BlockEntity;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.phys.BlockHitResult;
import net.minecraft.world.phys.Vec3;
import net.neoforged.bus.api.SubscribeEvent;
import net.neoforged.fml.common.EventBusSubscriber;
import net.neoforged.neoforge.common.util.FakePlayerFactory;
import net.neoforged.neoforge.event.RegisterCommandsEvent;

import java.util.ArrayList;
import java.util.List;

/**
 * Test only, op level 4. "/packpack probe use &lt;pos&gt;" clicks the block there with an empty hand, as a player's right-click
 * does, and "/packpack probe modules cost &lt;ticks&gt;" runs the tick of every searchlight and winch in the world's ships
 * for that many game ticks and says what each took on average, in nanoseconds a tick.
 */
@EventBusSubscriber(modid = PackPackTweaks.MOD_ID)
public final class SubModuleProbe {
    private SubModuleProbe() {
    }

    @SubscribeEvent
    public static void register(RegisterCommandsEvent event) {
        if (!Boolean.getBoolean(LaunchProbe.PROPERTY)) {
            return;
        }
        event.getDispatcher().register(Commands.literal("packpack").requires(source -> source.hasPermission(2))
                .then(Commands.literal("probe").requires(source -> source.hasPermission(4))
                        .then(Commands.literal("use").then(Commands.argument("pos", BlockPosArgument.blockPos())
                                .executes(c -> use(c.getSource(), BlockPosArgument.getLoadedBlockPos(c, "pos")))))
                        .then(Commands.literal("modules").then(Commands.literal("cost")
                                .then(Commands.argument("ticks", IntegerArgumentType.integer(1, 100000))
                                        .executes(c -> cost(c.getSource(), IntegerArgumentType.getInteger(c, "ticks"))))))));
    }

    private static int use(CommandSourceStack source, BlockPos pos) {
        ServerLevel level = source.getLevel();
        BlockState state = level.getBlockState(pos);
        InteractionResult result = state.useWithoutItem(level, FakePlayerFactory.getMinecraft(level),
                new BlockHitResult(Vec3.atCenterOf(pos), net.minecraft.core.Direction.UP, pos, false));
        source.sendSuccess(() -> Component.literal("use " + result + " " + level.getBlockState(pos)), false);
        return result.consumesAction() ? 1 : 0;
    }

    private static int cost(CommandSourceStack source, int ticks) {
        ServerLevel level = source.getLevel();
        List<SearchlightBlockEntity> lamps = new ArrayList<>();
        List<CargoWinchBlockEntity> winches = new ArrayList<>();
        for (ServerSubLevel ship : ShipSense.select(level, Vec3.ZERO, "all")) {
            for (BlockEntity be : ShipParts.all(level, ship)) {
                if (be instanceof SearchlightBlockEntity lamp) {
                    lamps.add(lamp);
                } else if (be instanceof CargoWinchBlockEntity winch) {
                    winches.add(winch);
                }
            }
        }
        long now = level.getGameTime();
        long lampNanos = time(ticks, now, t -> lamps.forEach(l -> l.tick(level, t)));
        long winchNanos = time(ticks, now, t -> winches.forEach(w -> w.tick(level, t)));
        String reply = "{\"lamps\":" + lamps.size() + ",\"winches\":" + winches.size() + ",\"ticks\":" + ticks
                + ",\"lamp_ns_per_tick\":" + (lamps.isEmpty() ? 0 : lampNanos / ticks / lamps.size())
                + ",\"winch_ns_per_tick\":" + (winches.isEmpty() ? 0 : winchNanos / ticks / winches.size()) + "}";
        source.sendSuccess(() -> Component.literal(reply), false);
        return 1;
    }

    private static long time(int ticks, long from, java.util.function.LongConsumer tick) {
        for (int warm = 0; warm < 200; warm++) {
            tick.accept(from + warm);
        }
        long start = System.nanoTime();
        for (int i = 0; i < ticks; i++) {
            tick.accept(from + i);
        }
        return System.nanoTime() - start;
    }
}
