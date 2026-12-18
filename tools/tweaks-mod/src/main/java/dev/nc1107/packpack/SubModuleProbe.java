package dev.nc1107.packpack;

import com.mojang.brigadier.arguments.IntegerArgumentType;
import dev.ryanhcode.sable.sublevel.ServerSubLevel;
import net.minecraft.commands.CommandSourceStack;
import net.minecraft.commands.Commands;
import net.minecraft.commands.arguments.coordinates.BlockPosArgument;
import net.minecraft.core.BlockPos;
import net.minecraft.network.chat.Component;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.core.Direction;
import net.minecraft.world.InteractionHand;
import net.minecraft.world.InteractionResult;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.context.UseOnContext;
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
 * for that many game ticks and says what each took on average, in nanoseconds a tick. "/packpack probe water &lt;pos&gt; &lt;radius&gt;"
 * counts the cells holding any fluid in the box around a position, which in a ship's plot is every cell water has got into.
 * "/packpack probe break &lt;pos&gt;" breaks the block there as a survival player's pickaxe does, through the break event.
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
                        .then(Commands.literal("beams").executes(c -> beams(c.getSource())))
                        .then(Commands.literal("break").then(Commands.argument("pos", BlockPosArgument.blockPos())
                                .executes(c -> breakAs(c.getSource(), BlockPosArgument.getLoadedBlockPos(c, "pos")))))
                        .then(Commands.literal("place").then(Commands.argument("on", BlockPosArgument.blockPos())
                                .executes(c -> place(c.getSource(), BlockPosArgument.getLoadedBlockPos(c, "on")))))
                        .then(Commands.literal("water").then(Commands.argument("pos", BlockPosArgument.blockPos())
                                .then(Commands.argument("radius", IntegerArgumentType.integer(1, 16))
                                        .executes(c -> water(c.getSource(), BlockPosArgument.getLoadedBlockPos(c, "pos"),
                                                IntegerArgumentType.getInteger(c, "radius"))))))
                        .then(Commands.literal("modules").then(Commands.literal("cost")
                                .then(Commands.argument("ticks", IntegerArgumentType.integer(1, 100000))
                                        .executes(c -> cost(c.getSource(), IntegerArgumentType.getInteger(c, "ticks"))))))));
    }

    private static int use(CommandSourceStack source, BlockPos pos) {
        ServerLevel level = source.getLevel();
        BlockState state = level.getBlockState(pos);
        InteractionResult result = state.useWithoutItem(level, FakePlayerFactory.getMinecraft(level),
                new BlockHitResult(Vec3.atCenterOf(pos), Direction.UP, pos, false));
        source.sendSuccess(() -> Component.literal("use " + result + " " + level.getBlockState(pos)), false);
        return result.consumesAction() ? 1 : 0;
    }

    private static int breakAs(CommandSourceStack source, BlockPos pos) {
        ServerLevel level = source.getLevel();
        String before = level.getBlockState(pos).toString();
        boolean broken = FakePlayerFactory.getMinecraft(level).gameMode.destroyBlock(pos);
        source.sendSuccess(() -> Component.literal("break " + broken + " " + before + " -> " + level.getBlockState(pos)), false);
        return broken ? 1 : 0;
    }

    private static int beams(CommandSourceStack source) {
        StringBuilder points = new StringBuilder();
        for (SearchlightBeam beam : source.getLevel().getEntities(HullSearchlight.BEAM.get(), b -> true)) {
            points.append(points.isEmpty() ? "" : ",").append(String.format(java.util.Locale.ROOT, "[%.3f,%.3f,%.3f]", beam.getX(), beam.getY(), beam.getZ()));
        }
        String reply = "{\"beams\":[" + points + "]}";
        source.sendSuccess(() -> Component.literal(reply), false);
        return 1;
    }

    private static int place(CommandSourceStack source, BlockPos on) {
        ServerLevel level = source.getLevel();
        var player = FakePlayerFactory.getMinecraft(level);
        ItemStack lamp = new ItemStack(HullSearchlight.ITEM.get());
        player.setItemInHand(InteractionHand.MAIN_HAND, lamp);
        InteractionResult result = lamp.useOn(new UseOnContext(level, player, InteractionHand.MAIN_HAND, lamp,
                new BlockHitResult(Vec3.atCenterOf(on).add(0, 0.5, 0), Direction.UP, on, false)));
        source.sendSuccess(() -> Component.literal("place " + result + " " + level.getBlockState(on.above())), false);
        return result.consumesAction() ? 1 : 0;
    }

    private static int water(CommandSourceStack source, BlockPos centre, int radius) {
        ServerLevel level = source.getLevel();
        int cells = 0;
        StringBuilder first = new StringBuilder();
        for (BlockPos pos : BlockPos.betweenClosed(centre.offset(-radius, -radius, -radius), centre.offset(radius, radius, radius))) {
            if (!level.getFluidState(pos).isEmpty()) {
                cells++;
                if (cells <= 6) {
                    first.append(" ").append(pos.toShortString()).append("=").append(level.getBlockState(pos));
                }
            }
        }
        int found = cells;
        source.sendSuccess(() -> Component.literal("water " + found + first), false);
        return found;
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
