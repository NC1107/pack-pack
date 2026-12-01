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
    /** The shaft seal's speed ratio is the governor's actuator: the screw's rpm is the thruster's times it. */
    static final List<String> SEAL = List.of("Speed", "Network", "Ratio");

    /**
     * The relic helm's block entity fields, and the keys of its Governor compound. This is the contract the
     * helm's HelmBlockEntity writes to and tests/e2e/fixtures/ship_v1.schema.json ($defs.helm_nbt) describes;
     * HelmContractTest holds the two together, so a rename has to change both.
     */
    public static final List<String> HELM = List.of("Mode", "Target", "Clearance", "HoldDepth", "HeadingHold", "Writes",
            "DistanceUnderWay", "Governor");
    public static final List<String> HELM_GOVERNOR = List.of("State", "Reason", "Limit", "Obstacle");

    /** A Create redstone link: the two items of its frequency and what it transmits or has received. */
    static final List<String> LINK = List.of("FrequencyFirst", "FrequencyLast", "Transmit", "Receive");
    static final List<String> TYPEWRITER = List.of("Keys");
    /** Levers are not block entities; the telemetry gives them the one field that matters. */
    static final List<String> LEVER = List.of("Powered");

    /**
     * Block entities named in the telemetry besides every kinetic one, with the fields to keep. The ballast pump
     * controller is a Create pump and so a kinetic block entity already; it is listed so that the census names its
     * Speed on purpose: the sub's depth authority depends on it turning at about four times the thruster.
     */
    static final Map<String, List<String>> NAMED = Map.of(
            "create_submarine:command_sub", COMPUTER,
            "create_submarine:pump_controller", KINETIC,
            "packpack_tweaks:relic_shaft_seal", SEAL,
            "packpack_tweaks:relic_helm", HELM,
            "create:redstone_link", LINK,
            "simulated:linked_typewriter", TYPEWRITER);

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
