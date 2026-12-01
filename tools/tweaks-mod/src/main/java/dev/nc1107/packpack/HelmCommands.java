package dev.nc1107.packpack;

import com.google.gson.JsonArray;
import com.google.gson.JsonObject;
import com.mojang.brigadier.context.CommandContext;
import dev.ryanhcode.sable.sublevel.ServerSubLevel;
import net.minecraft.commands.CommandSourceStack;
import net.minecraft.commands.Commands;
import net.minecraft.core.BlockPos;
import net.minecraft.network.chat.Component;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.phys.Vec3;
import net.neoforged.bus.api.SubscribeEvent;
import net.neoforged.fml.common.EventBusSubscriber;
import net.neoforged.neoforge.event.RegisterCommandsEvent;

import java.util.Comparator;
import java.util.List;
import java.util.Optional;
import java.util.UUID;

/**
 * "/packpack helm launch" does what a right-click on the nearest relic helm does, and
 * "/packpack helm status" says which launch checks pass, so a test drives the player's own path
 * without a client.
 */
@EventBusSubscriber(modid = PackPackTweaks.MOD_ID)
public final class HelmCommands {

    /** A helm in the world, and the ship it is on if it has been launched. */
    private record Found(BlockPos pos, UUID ship, double distanceSqr) {
    }

    private HelmCommands() {
    }

    @SubscribeEvent
    public static void onCommands(RegisterCommandsEvent event) {
        event.getDispatcher().register(Commands.literal("packpack").requires(source -> source.hasPermission(2))
                .then(Commands.literal("helm")
                        .then(Commands.literal("launch").executes(HelmCommands::launch))
                        .then(Commands.literal("status").executes(HelmCommands::status))));
    }

    private static int launch(CommandContext<CommandSourceStack> context) {
        CommandSourceStack source = context.getSource();
        Optional<Found> helm = nearestHelm(source);
        if (helm.isEmpty()) {
            source.sendFailure(Component.literal("no relic helm found"));
            return 0;
        }
        ServerLevel level = source.getLevel();
        BlockState state = level.getBlockState(helm.get().pos());
        RelicHelm.Result result = RelicHelm.launch(state, level, helm.get().pos());
        JsonObject json = new JsonObject();
        json.addProperty("result", result.key());
        json.addProperty("launched", result.launched());
        json.addProperty("message", result.message().getString());
        source.sendSuccess(() -> Component.literal(json.toString()), false);
        return result.launched() ? 1 : 0;
    }

    private static int status(CommandContext<CommandSourceStack> context) {
        CommandSourceStack source = context.getSource();
        Optional<Found> helm = nearestHelm(source);
        if (helm.isEmpty()) {
            source.sendFailure(Component.literal("no relic helm found"));
            return 0;
        }
        ServerLevel level = source.getLevel();
        BlockPos pos = helm.get().pos();
        JsonObject json = new JsonObject();
        json.add("helm", ShipJson.array(new int[]{pos.getX(), pos.getY(), pos.getZ()}));
        json.addProperty("ship", helm.get().ship() == null ? null : helm.get().ship().toString());
        boolean launched = level.getBlockState(pos).getValue(RelicHelm.LAUNCHED);
        json.addProperty("launched", launched);
        JsonArray checks = new JsonArray();
        boolean ready = true;
        for (RelicHelm.Check check : RelicHelm.checks(level, pos)) {
            JsonObject entry = new JsonObject();
            entry.addProperty("name", check.name());
            entry.addProperty("ok", check.ok());
            entry.addProperty("detail", check.detail());
            checks.add(entry);
            ready &= check.ok();
        }
        json.add("checks", checks);
        json.addProperty("ready", ready && !launched);
        source.sendSuccess(() -> Component.literal(json.toString()), false);
        return 1;
    }

    /** The helm closest to the command source: in the start sub's footprint, or on any loaded ship. */
    private static Optional<Found> nearestHelm(CommandSourceStack source) {
        ServerLevel level = source.getLevel();
        Vec3 from = source.getPosition();
        Start start = StartStorage.current(level.getServer());
        BlockPos spawn = level.getSharedSpawnPos();
        Start.IntBox box = start.launchBox().offset(spawn);
        List<Found> found = new java.util.ArrayList<>();
        for (BlockPos pos : BlockPos.betweenClosed(box.min(), box.max())) {
            if (level.getBlockState(pos).is(RelicHelm.BLOCK.get())) {
                found.add(new Found(pos.immutable(), null, pos.getCenter().distanceToSqr(from)));
            }
        }
        for (ServerSubLevel ship : ShipSense.select(level, from, "all")) {
            BlockPos plotPos = ShipSense.helmPos(level, ship);
            if (plotPos != null) {
                Vec3 world = ship.logicalPose().transformPosition(plotPos.getCenter());
                found.add(new Found(plotPos, ship.getUniqueId(), world.distanceToSqr(from)));
            }
        }
        return found.stream().min(Comparator.comparingDouble(Found::distanceSqr));
    }
}
