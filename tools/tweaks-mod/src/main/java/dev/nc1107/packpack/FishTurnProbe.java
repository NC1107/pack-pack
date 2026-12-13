package dev.nc1107.packpack;

import com.google.gson.JsonObject;
import com.mojang.brigadier.arguments.IntegerArgumentType;
import java.util.ArrayList;
import java.util.Collections;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.TreeMap;
import net.minecraft.commands.CommandSourceStack;
import net.minecraft.commands.Commands;
import net.minecraft.network.chat.Component;
import net.minecraft.util.Mth;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.entity.EntityType;
import net.minecraft.world.phys.Vec3;
import net.neoforged.bus.api.SubscribeEvent;
import net.neoforged.fml.common.EventBusSubscriber;
import net.neoforged.neoforge.event.RegisterCommandsEvent;
import net.neoforged.neoforge.event.tick.ServerTickEvent;

/**
 * Test only, op level 4: "/packpack probe fishturns &lt;ticks&gt;" follows every overworld entity tagged
 * packpack_fishturn for that many ticks and "/packpack probe fishturns report" answers with how far each turned from
 * one tick to the next: yaw and pitch percentiles, and how often a fish swung one way and straight back the next tick.
 * A school that snaps its heading about shows as big steps and reversals; one that turns smoothly does not.
 */
@EventBusSubscriber(modid = PackPackTweaks.MOD_ID)
public final class FishTurnProbe {
    static final String TAG = "packpack_fishturn";
    /** A swing at least this big each way on two ticks running counts as a flip back. */
    static final float REVERSAL_DEGREES = 20f;

    private static int ticksLeft;
    private static int ticksRecorded;
    private static final Map<Integer, float[]> LAST = new HashMap<>();
    private static final Map<String, Kind> KINDS = new TreeMap<>();

    private FishTurnProbe() {
    }

    /** The one-tick turns of every fish of one kind. */
    private static final class Kind {
        final Set<Integer> fish = new HashSet<>();
        final List<Float> yawSteps = new ArrayList<>();
        final List<Float> pitchSteps = new ArrayList<>();
        int reversals;
    }

    @SubscribeEvent
    public static void register(RegisterCommandsEvent event) {
        if (!Boolean.getBoolean(LaunchProbe.PROPERTY)) {
            return;
        }
        event.getDispatcher().register(Commands.literal("packpack").requires(source -> source.hasPermission(2))
                .then(Commands.literal("probe").requires(source -> source.hasPermission(4))
                        .then(Commands.literal("fishturns")
                                .then(Commands.literal("report").executes(c -> report(c.getSource())))
                                .then(Commands.argument("ticks", IntegerArgumentType.integer(1, 12_000))
                                        .executes(c -> start(c.getSource(), IntegerArgumentType.getInteger(c, "ticks")))))));
    }

    private static int start(CommandSourceStack source, int ticks) {
        LAST.clear();
        KINDS.clear();
        ticksRecorded = 0;
        ticksLeft = ticks;
        source.sendSuccess(() -> Component.literal("fishturns recording " + ticks), false);
        return 1;
    }

    @SubscribeEvent
    public static void tick(ServerTickEvent.Post event) {
        if (ticksLeft <= 0) {
            return;
        }
        ticksLeft--;
        ticksRecorded++;
        for (Entity fish : event.getServer().overworld().getAllEntities()) {
            if (!fish.getTags().contains(TAG) || !fish.isAlive()) {
                continue;
            }
            Kind kind = KINDS.computeIfAbsent(EntityType.getKey(fish.getType()).toString(), name -> new Kind());
            kind.fish.add(fish.getId());
            float yaw = fish.getYRot();
            float pitch = fish.getXRot();
            float[] last = LAST.get(fish.getId());
            float yawStep = 0f;
            if (last != null) {
                yawStep = Mth.wrapDegrees(yaw - last[0]);
                kind.yawSteps.add(Math.abs(yawStep));
                kind.pitchSteps.add(Math.abs(pitch - last[1]));
                if (Math.abs(yawStep) >= REVERSAL_DEGREES && Math.abs(last[2]) >= REVERSAL_DEGREES
                        && Math.signum(yawStep) != Math.signum(last[2])) {
                    kind.reversals++;
                }
            }
            LAST.put(fish.getId(), new float[] {yaw, pitch, yawStep});
        }
    }

    private static int report(CommandSourceStack source) {
        JsonObject json = new JsonObject();
        json.addProperty("running", ticksLeft > 0);
        json.addProperty("ticks", ticksRecorded);
        JsonObject spread = spread(source);
        JsonObject kinds = new JsonObject();
        KINDS.forEach((name, kind) -> {
            JsonObject row = new JsonObject();
            row.addProperty("fish", kind.fish.size());
            row.addProperty("steps", kind.yawSteps.size());
            row.add("yaw", percentiles(kind.yawSteps));
            row.add("pitch", percentiles(kind.pitchSteps));
            row.addProperty("reversals", kind.reversals);
            if (spread.has(name)) {
                row.add("spread", spread.get(name));
            }
            kinds.add(name, row);
        });
        json.add("kinds", kinds);
        source.sendSuccess(() -> Component.literal(json.toString()), false);
        return 1;
    }

    /** For each kind followed, the mean distance of its fish from their middle: how tight the school still is. */
    private static JsonObject spread(CommandSourceStack source) {
        Map<String, List<Vec3>> byKind = new HashMap<>();
        for (Entity fish : source.getServer().overworld().getAllEntities()) {
            if (fish.getTags().contains(TAG) && fish.isAlive()) {
                byKind.computeIfAbsent(EntityType.getKey(fish.getType()).toString(), kind -> new ArrayList<>()).add(fish.position());
            }
        }
        JsonObject json = new JsonObject();
        byKind.forEach((kind, positions) -> {
            Vec3 middle = positions.stream().reduce(Vec3.ZERO, Vec3::add).scale(1.0 / positions.size());
            json.addProperty(kind, Math.round(positions.stream().mapToDouble(middle::distanceTo).average().orElse(0) * 10) / 10.0);
        });
        return json;
    }

    private static JsonObject percentiles(List<Float> steps) {
        JsonObject json = new JsonObject();
        if (steps.isEmpty()) {
            return json;
        }
        List<Float> sorted = new ArrayList<>(steps);
        Collections.sort(sorted);
        for (int percent : new int[] {50, 90, 99}) {
            json.addProperty("p" + percent, sorted.get(Math.min(sorted.size() - 1, sorted.size() * percent / 100)));
        }
        json.addProperty("max", sorted.get(sorted.size() - 1));
        json.addProperty("over45", sorted.stream().filter(step -> step > 45f).count());
        return json;
    }
}
