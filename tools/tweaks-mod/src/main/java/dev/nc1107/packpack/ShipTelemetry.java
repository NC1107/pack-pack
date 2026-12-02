package dev.nc1107.packpack;

import com.google.gson.JsonObject;
import com.mojang.brigadier.CommandDispatcher;
import com.mojang.brigadier.arguments.IntegerArgumentType;
import com.mojang.brigadier.arguments.StringArgumentType;
import com.mojang.brigadier.context.CommandContext;
import com.mojang.brigadier.builder.ArgumentBuilder;
import com.mojang.logging.LogUtils;
import dev.ryanhcode.sable.sublevel.ServerSubLevel;
import net.minecraft.commands.CommandSourceStack;
import net.minecraft.commands.Commands;
import net.minecraft.network.chat.Component;
import net.minecraft.resources.ResourceKey;
import net.minecraft.server.MinecraftServer;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.level.Level;
import net.neoforged.bus.api.SubscribeEvent;
import net.neoforged.fml.common.EventBusSubscriber;
import net.neoforged.neoforge.event.RegisterCommandsEvent;
import net.neoforged.neoforge.event.server.ServerStartingEvent;
import net.neoforged.neoforge.event.server.ServerStoppingEvent;
import net.neoforged.neoforge.event.tick.ServerTickEvent;
import org.slf4j.Logger;

import java.io.BufferedWriter;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.UUID;
import java.util.regex.Pattern;

/**
 * "/packpack ship": what a Sable ship is doing, for tests and for anyone debugging one. It prints
 * one JSON line per ship (schema packpack-ship/1, see {@link ShipJson}), lists the blocks aboard,
 * or records samples to logs/packpack-ship/&lt;run id&gt;.jsonl. The file, not the chat text, is the
 * record a test reads.
 */
@EventBusSubscriber(modid = PackPackTweaks.MOD_ID)
public final class ShipTelemetry {
    private static final Logger LOGGER = LogUtils.getLogger();
    private static final Pattern RUN_ID = Pattern.compile("[A-Za-z0-9_.-]{1,64}");
    private static final String DEFAULT_WHO = "nearest";

    private record Recording(String runId, int every, String who, ResourceKey<Level> dimension, BufferedWriter out) {
    }

    private static final List<Recording> RECORDINGS = new ArrayList<>();

    private ShipTelemetry() {
    }

    @SubscribeEvent
    public static void onCommands(RegisterCommandsEvent event) {
        CommandDispatcher<CommandSourceStack> dispatcher = event.getDispatcher();
        dispatcher.register(Commands.literal("packpack").requires(source -> source.hasPermission(2))
                .then(Commands.literal("ship")
                        .executes(c -> json(c, DEFAULT_WHO))
                        .then(withWho(Commands.literal("json"), ShipTelemetry::json))
                        .then(withWho(Commands.literal("blocks"), ShipTelemetry::blocks))
                        .then(Commands.literal("record")
                                .then(Commands.argument("every", IntegerArgumentType.integer(1))
                                        .then(withWho(Commands.argument("run_id", StringArgumentType.word()), ShipTelemetry::record))))
                        .then(Commands.literal("stop").executes(ShipTelemetry::stop))));
    }

    @FunctionalInterface
    private interface WhoCommand {
        int run(CommandContext<CommandSourceStack> context, String who);
    }

    /** Adds the optional "nearest", "all" or ship id argument after a subcommand. */
    private static <T extends ArgumentBuilder<CommandSourceStack, T>> T withWho(T node, WhoCommand command) {
        return node.executes(c -> command.run(c, DEFAULT_WHO))
                .then(Commands.argument("who", StringArgumentType.word()).executes(c -> command.run(c, StringArgumentType.getString(c, "who"))));
    }

    private static int json(CommandContext<CommandSourceStack> context, String who) {
        CommandSourceStack source = context.getSource();
        List<ServerSubLevel> ships = ships(source, who);
        if (ships == null) {
            return 0;
        }
        for (ServerSubLevel ship : ships) {
            say(source, ShipJson.toJson(ShipSense.sample(source.getLevel(), ship)));
        }
        return ships.size();
    }

    private static int blocks(CommandContext<CommandSourceStack> context, String who) {
        CommandSourceStack source = context.getSource();
        List<ServerSubLevel> ships = ships(source, who);
        if (ships == null) {
            return 0;
        }
        for (ServerSubLevel ship : ships) {
            say(source, ShipSense.blocks(source.getLevel(), ship));
        }
        return ships.size();
    }

    private static List<ServerSubLevel> ships(CommandSourceStack source, String who) {
        if (!who.equals("nearest") && !who.equals("all") && ShipSense.parseUuid(who) == null) {
            source.sendFailure(Component.literal("expected nearest, all or a ship uuid, got " + who));
            return null;
        }
        List<ServerSubLevel> ships = ShipSense.select(source.getLevel(), source.getPosition(), who);
        if (ships.isEmpty()) {
            source.sendFailure(Component.literal("no loaded ship matches " + who));
            return null;
        }
        return ships;
    }

    private static void say(CommandSourceStack source, JsonObject json) {
        source.sendSuccess(() -> Component.literal(json.toString()), false);
    }

    private static int record(CommandContext<CommandSourceStack> context, String who) {
        CommandSourceStack source = context.getSource();
        String runId = StringArgumentType.getString(context, "run_id");
        int every = IntegerArgumentType.getInteger(context, "every");
        if (!RUN_ID.matcher(runId).matches()) {
            source.sendFailure(Component.literal("a run id is letters, digits, dot, dash and underscore"));
            return 0;
        }
        if (RECORDINGS.stream().anyMatch(r -> r.runId().equals(runId))) {
            source.sendFailure(Component.literal("already recording " + runId));
            return 0;
        }
        List<ServerSubLevel> ships = ships(source, who);
        if (ships == null) {
            return 0;
        }
        String tracked = who.equals("nearest") ? ships.get(0).getUniqueId().toString() : who;
        try {
            Path dir = source.getServer().getServerDirectory().resolve("logs").resolve("packpack-ship");
            Files.createDirectories(dir);
            BufferedWriter out = Files.newBufferedWriter(dir.resolve(runId + ".jsonl"), StandardCharsets.UTF_8);
            RECORDINGS.add(new Recording(runId, every, tracked, source.getLevel().dimension(), out));
        } catch (IOException e) {
            source.sendFailure(Component.literal("cannot open the log: " + e.getMessage()));
            return 0;
        }
        source.sendSuccess(() -> Component.literal("recording " + runId + " every " + every + " ticks for " + tracked), false);
        return 1;
    }

    private static int stop(CommandContext<CommandSourceStack> context) {
        int stopped = RECORDINGS.size();
        closeAll();
        context.getSource().sendSuccess(() -> Component.literal("stopped " + stopped + " recordings"), false);
        return stopped;
    }

    @SubscribeEvent
    public static void onTick(ServerTickEvent.Post event) {
        if (RECORDINGS.isEmpty()) {
            return;
        }
        MinecraftServer server = event.getServer();
        for (Recording recording : new ArrayList<>(RECORDINGS)) {
            if (server.getTickCount() % recording.every() != 0) {
                continue;
            }
            ServerLevel level = server.getLevel(recording.dimension());
            if (level != null) {
                write(recording, sampleLines(level, recording));
            }
        }
    }

    private static List<JsonObject> sampleLines(ServerLevel level, Recording recording) {
        List<JsonObject> lines = new ArrayList<>();
        long wall = System.currentTimeMillis();
        if (recording.who().equals("all")) {
            for (ServerSubLevel ship : ShipSense.select(level, StartStorage.origin(level).getCenter(), "all")) {
                lines.add(ShipJson.toJson(ShipSense.sample(level, ship)));
            }
        } else {
            List<ServerSubLevel> ships = ShipSense.select(level, StartStorage.origin(level).getCenter(), recording.who());
            UUID id = ShipSense.parseUuid(recording.who());
            lines.add(ships.isEmpty()
                    ? ShipJson.unloaded(level.getGameTime(), recording.who(), id != null && ShipSense.forceloaded(level, id))
                    : ShipJson.toJson(ShipSense.sample(level, ships.get(0))));
        }
        for (JsonObject line : lines) {
            line.addProperty("run_id", recording.runId());
            line.addProperty("wall_ms", wall);
        }
        return lines;
    }

    private static void write(Recording recording, List<JsonObject> lines) {
        try {
            for (JsonObject line : lines) {
                recording.out().write(line.toString());
                recording.out().newLine();
            }
            recording.out().flush();
        } catch (IOException e) {
            LOGGER.error("Writing ship telemetry for {} failed; stopping it", recording.runId(), e);
            RECORDINGS.remove(recording);
        }
    }

    // The contact log and the sensing caches are static, and one JVM can run several servers in turn (singleplayer
    // world switching), so each server starts and ends with them empty and a run's counts are its own.
    @SubscribeEvent
    public static void onServerStarting(ServerStartingEvent event) {
        HelmCommands.forget();
        ContactLog.clear();
        ShipSense.forget();
        LaunchGuard.forget();
    }

    @SubscribeEvent
    public static void onServerStopping(ServerStoppingEvent event) {
        closeAll();
        HelmCommands.forget();
        ShipSense.forget();
        LaunchGuard.forget();
        ContactLog.clear();
    }

    private static void closeAll() {
        for (Recording recording : RECORDINGS) {
            try {
                recording.out().close();
            } catch (IOException e) {
                LOGGER.warn("Closing ship telemetry for {} failed", recording.runId(), e);
            }
        }
        RECORDINGS.clear();
    }
}
