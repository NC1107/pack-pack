package dev.nc1107.packpack;

import com.google.gson.JsonObject;
import com.mojang.serialization.JsonOps;
import net.minecraft.nbt.CompoundTag;
import net.minecraft.nbt.NbtOps;

import java.util.List;
import java.util.Map;

/** Picks the few block entity fields a test cares about and turns them into JSON. */
public final class NbtSubset {
    /** The fields of Deep Seas' computer the depth tests read. */
    static final List<String> COMPUTER = List.of("Depth", "TargetDepth", "AutoTarget", "Fill", "Pumps", "Status", "SpeedMode", "Autopilot");
    static final List<String> KINETIC = List.of("Speed", "Network");

    /** Block entities named in the telemetry besides every kinetic one, with the fields to keep. */
    static final Map<String, List<String>> NAMED = Map.of(
            "create_submarine:command_sub", COMPUTER,
            "packpack_tweaks:relic_helm", List.of("Mode", "Target", "Clearance", "HoldDepth", "HeadingHold", "Governor", "DistanceUnderWay"));

    private NbtSubset() {
    }

    public static JsonObject of(CompoundTag tag, List<String> keys) {
        JsonObject out = new JsonObject();
        for (String key : keys) {
            if (tag.contains(key)) {
                out.add(key, NbtOps.INSTANCE.convertTo(JsonOps.INSTANCE, tag.get(key)));
            }
        }
        return out;
    }
}
