package dev.nc1107.packpack;

import com.mojang.brigadier.arguments.LongArgumentType;
import com.mojang.brigadier.context.CommandContext;
import net.minecraft.commands.CommandSourceStack;
import net.minecraft.commands.Commands;
import net.minecraft.core.BlockPos;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.network.chat.Component;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.level.block.entity.BlockEntity;
import net.neoforged.bus.api.SubscribeEvent;
import net.neoforged.fml.common.EventBusSubscriber;
import net.neoforged.neoforge.event.RegisterCommandsEvent;

import java.util.Optional;
import java.util.TreeMap;

/**
 * {@code /packpack vents status} counts what the nearest loaded vent field holds, ore spot by ore and sulfur crusts, and
 * {@code /packpack vents age <ticks>} sets its core's clocks back, so a test need not run days of ticks for the ore to grow.
 */
@EventBusSubscriber(modid = PackPackTweaks.MOD_ID)
public final class VentCommands {
    private static final com.google.gson.Gson GSON = new com.google.gson.Gson();

    private VentCommands() {
    }

    @SubscribeEvent
    public static void onRegisterCommands(RegisterCommandsEvent event) {
        event.getDispatcher().register(Commands.literal("packpack").requires(source -> source.hasPermission(2))
                .then(Commands.literal("vents")
                        .then(Commands.literal("status").executes(VentCommands::status))
                        .then(Commands.literal("age").then(Commands.argument("ticks", LongArgumentType.longArg(0)).executes(VentCommands::age)))));
    }

    private static Optional<VentLayout.Site> nearest(CommandContext<CommandSourceStack> context) {
        return VentLayout.nearest(context.getSource().getPosition().x, context.getSource().getPosition().z);
    }

    private static int status(CommandContext<CommandSourceStack> context) {
        CommandSourceStack source = context.getSource();
        Optional<VentLayout.Site> site = nearest(context);
        if (site.isEmpty()) {
            source.sendFailure(Component.literal("no vent field"));
            return 0;
        }
        ServerLevel level = source.getLevel();
        TreeMap<String, Integer> grown = new TreeMap<>();
        TreeMap<String, Integer> spots = new TreeMap<>();
        int unloaded = 0;
        int empty = 0;
        for (VentLayout.OreSpot spot : VentLayout.plan(site.get()).ores()) {
            BlockPos pos = new BlockPos(site.get().x() + spot.dx(), VentFields.floorTop() + spot.dy(), site.get().z() + spot.dz());
            spots.merge(spot.ore().name(), 1, Integer::sum);
            if (!level.hasChunkAt(pos)) {
                unloaded++;
            } else if (VentFields.VentCoreEntity.isEmpty(level, pos)) {
                empty++;
            } else if (BuiltInRegistries.BLOCK.getKey(level.getBlockState(pos).getBlock()).toString().equals(spot.ore().block())) {
                grown.merge(spot.ore().name(), 1, Integer::sum);
            }
        }
        int crustSpots = 0;
        int crusts = 0;
        int crustGaps = 0;
        for (VentLayout.CrustSpot spot : VentLayout.plan(site.get()).crusts()) {
            BlockPos pos = new BlockPos(site.get().x() + spot.dx(), VentFields.floorTop() + spot.dy(), site.get().z() + spot.dz());
            crustSpots++;
            if (level.hasChunkAt(pos)) {
                crusts += level.getBlockState(pos).is(VentFields.CRUST.get()) ? 1 : 0;
                crustGaps += VentFields.VentCoreEntity.isCrustGap(level, pos) ? 1 : 0;
            }
        }
        boolean core = level.hasChunkAt(new BlockPos(site.get().x(), VentLayout.coreY(), site.get().z()))
                && level.getBlockState(new BlockPos(site.get().x(), VentLayout.coreY(), site.get().z())).is(VentFields.CORE.get());
        String json = "{\"x\":" + site.get().x() + ",\"z\":" + site.get().z() + ",\"core\":" + core
                + ",\"crust_spots\":" + crustSpots + ",\"crusts\":" + crusts + ",\"crust_gaps\":" + crustGaps + ",\"unloaded\":" + unloaded + ",\"empty\":" + empty + ",\"spots\":" + GSON.toJson(spots) + ",\"grown\":" + GSON.toJson(grown) + "}";
        source.sendSuccess(() -> Component.literal(json), false);
        return 1;
    }

    private static int age(CommandContext<CommandSourceStack> context) {
        CommandSourceStack source = context.getSource();
        Optional<VentLayout.Site> site = nearest(context);
        BlockEntity entity = site.map(s -> source.getLevel().getBlockEntity(new BlockPos(s.x(), VentLayout.coreY(), s.z()))).orElse(null);
        if (!(entity instanceof VentFields.VentCoreEntity core)) {
            source.sendFailure(Component.literal("no loaded vent core"));
            return 0;
        }
        core.age(LongArgumentType.getLong(context, "ticks"));
        source.sendSuccess(() -> Component.literal("aged"), false);
        return 1;
    }
}
