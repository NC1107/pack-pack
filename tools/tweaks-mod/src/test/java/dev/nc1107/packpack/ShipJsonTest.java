package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import net.minecraft.nbt.CompoundTag;
import org.junit.jupiter.api.Test;

class ShipJsonTest {

    private static ShipJson.Sample sample(Double clearance, List<Double> bumpers) {
        ShipJson.Terrain terrain = new ShipJson.Terrain(clearance, clearance == null ? null : -16, new double[]{10.5, 3.2, 0.5},
                false, new double[]{1, 0}, 27, 22.0, bumpers, false);
        CompoundTag nbt = new CompoundTag();
        nbt.putInt("TargetDepth", 194);
        nbt.putInt("Fill", 40);
        JsonObject named = new JsonObject();
        named.add("create_submarine:command_sub", new com.google.gson.JsonArray());
        named.getAsJsonArray("create_submarine:command_sub").add(entry(nbt));
        named.add("create_submarine:pump_controller", new com.google.gson.JsonArray());
        named.getAsJsonArray("create_submarine:pump_controller").add(pump());
        ShipJson.Contacts contacts = new ShipJson.Contacts(1, 4, 1,
                List.of(new ContactLog.Contact(1200, null, 2.5, 3.0, -15.0, 4.0, true)));
        return new ShipJson.Sample(1234, "6a8f0f3c-0000-4000-8000-000000000001", null, false,
                new double[]{10.5, 3.2, 0.5}, new double[]{0, 0, 0, 1}, Attitude.of(new double[]{1, 0, 0}, new double[]{0, 1, 0}),
                new double[]{3, -0.1, 0}, new double[]{3, -0.1, 0}, 3.0, 0.0, new double[]{0, 0, 0},
                9800.0, new double[]{12.5, 4.0, 12.5}, new int[]{0, 0, 0}, new int[]{26, 9, 24},
                new double[]{-2, -9, -12}, new double[]{25, 1, 13}, -9.0, terrain, helm(), deepSeas(), contacts, named);
    }

    /** The relic helm slowing the sub for a rise: the drive is at a quarter step. */
    private static JsonObject helm() {
        CompoundTag governor = new CompoundTag();
        governor.putString("State", "LIMIT");
        governor.putString("Reason", "rising_ground");
        governor.putDouble("Limit", 0.25);
        governor.putIntArray("Obstacle", new int[]{374, 44, 85});
        CompoundTag nbt = new CompoundTag();
        nbt.putString("Mode", "FOLLOW");
        nbt.putDouble("Target", 190.0);
        nbt.putDouble("Clearance", 5.0);
        nbt.putInt("Writes", 3);
        nbt.putDouble("DistanceUnderWay", 40.5);
        nbt.put("Governor", governor);
        JsonObject state = new JsonObject();
        state.addProperty("facing", "south");
        state.addProperty("launched", "true");
        JsonObject out = new JsonObject();
        out.add("pos", ShipJson.array(new int[]{21, 4, 5}));
        out.add("state", state);
        out.add("nbt", NbtSubset.of(nbt, NbtSubset.HELM));
        return out;
    }

    /** What Deep Seas reports for a sealed cabin on a ship rated for 400 m. */
    private static JsonObject deepSeas() {
        JsonObject weakest = new JsonObject();
        weakest.addProperty("block", "packpack_tweaks:relic_hull");
        weakest.addProperty("depth", 400);
        weakest.addProperty("factor", 1.0);
        JsonObject out = new JsonObject();
        out.addProperty("cabin_sealed", true);
        out.addProperty("cabin_internal", 851);
        out.addProperty("hermetic", true);
        out.addProperty("hull_limit", 400);
        out.add("weakest", weakest);
        out.addProperty("cracks", 0);
        out.add("crack_cells", new com.google.gson.JsonArray());
        out.addProperty("breached", false);
        out.addProperty("doomed", false);
        return out;
    }

    /** The ballast pump controller as a kinetic block entity: its rotation is what the engine asserts is four times the thruster's. */
    private static JsonObject pump() {
        CompoundTag network = new CompoundTag();
        network.putFloat("Stress", 40.0f);
        network.putFloat("Capacity", 512.0f);
        CompoundTag nbt = new CompoundTag();
        nbt.putFloat("Speed", 192.0f);
        nbt.put("Network", network);
        nbt.putString("id", "create_submarine:pump_controller");
        JsonObject entry = new JsonObject();
        entry.add("pos", ShipJson.array(new int[]{6, 1, 2}));
        entry.add("nbt", NbtSubset.of(nbt, NbtSubset.NAMED.get("create_submarine:pump_controller")));
        return entry;
    }

    private static JsonObject entry(CompoundTag nbt) {
        JsonObject entry = new JsonObject();
        entry.add("pos", ShipJson.array(new int[]{4, 4, 4}));
        entry.add("nbt", NbtSubset.of(nbt, NbtSubset.COMPUTER));
        return entry;
    }

    @Test
    void aLoadedShipHasExactlyTheDocumentedKeysInOrder() {
        JsonObject json = ShipJson.toJson(sample(7.0, java.util.Arrays.asList(12.0, null, 30.5, null)));
        assertEquals(ShipJson.KEYS, new ArrayList<>(json.keySet()));
        assertEquals("packpack-ship/1", json.get("schema").getAsString());
        assertTrue(json.get("loaded").getAsBoolean());
    }

    @Test
    void theBumperMinimumIsTheNearestBumper() {
        JsonObject json = ShipJson.toJson(sample(7.0, java.util.Arrays.asList(12.0, null, 6.25, 30.0)));
        assertEquals(6.25, json.get("bumper_min").getAsDouble());
        assertEquals(4, json.getAsJsonArray("bumpers").size());
        assertTrue(json.getAsJsonArray("bumpers").get(1).isJsonNull());
    }

    @Test
    void noBumperHitAndNoFloorAreNull() {
        JsonObject json = ShipJson.toJson(sample(null, java.util.Arrays.asList(null, null, null, null)));
        assertTrue(json.get("bumper_min").isJsonNull());
        assertTrue(json.get("clearance_below").isJsonNull());
        assertTrue(json.get("floor_below").isJsonNull());
        assertEquals(ShipJson.KEYS, new ArrayList<>(json.keySet()));
    }

    @Test
    void verticalSpeedComesFromTheWorldVelocity() {
        JsonObject json = ShipJson.toJson(sample(7.0, List.of()));
        assertEquals(-0.1, json.get("vy").getAsDouble(), 1e-9);
        assertEquals(3.0, json.get("hspeed").getAsDouble(), 1e-9);
    }

    @Test
    void contactsCarryTheirPositionAndWhetherTheyWereTerrain() {
        JsonObject last = ShipJson.toJson(sample(7.0, List.of())).getAsJsonObject("contacts").getAsJsonArray("last").get(0).getAsJsonObject();
        assertEquals(1200, last.get("tick").getAsLong());
        assertEquals(2.5, last.get("impact_velocity").getAsDouble());
        assertTrue(last.get("terrain").getAsBoolean());
        assertEquals(3, last.getAsJsonArray("pos").size());
    }

    @Test
    void namedBlocksKeepOnlyTheirListedFields() {
        JsonObject nbt = ShipJson.toJson(sample(7.0, List.of())).getAsJsonObject("blocks")
                .getAsJsonArray("create_submarine:command_sub").get(0).getAsJsonObject().getAsJsonObject("nbt");
        assertEquals(194, nbt.get("TargetDepth").getAsInt());
        assertEquals(40, nbt.get("Fill").getAsInt());
        assertEquals(2, nbt.size());
    }

    @Test
    void theBallastPumpControllersSpeedIsInTheCensus() {
        JsonObject nbt = ShipJson.toJson(sample(7.0, List.of())).getAsJsonObject("blocks")
                .getAsJsonArray("create_submarine:pump_controller").get(0).getAsJsonObject().getAsJsonObject("nbt");
        assertEquals(192.0, nbt.get("Speed").getAsDouble());
        assertEquals(512.0, nbt.getAsJsonObject("Network").get("Capacity").getAsDouble());
        assertEquals(2, nbt.size());
    }

    @Test
    void anUnloadedShipOnlyHasItsIdentity() {
        JsonObject json = ShipJson.unloaded(99, "abc", true);
        assertEquals(List.of("schema", "tick", "uuid", "loaded", "forceloaded"), new ArrayList<>(json.keySet()));
        assertEquals(false, json.get("loaded").getAsBoolean());
    }

    @Test
    void theCheckedInSampleStaysInStepWithTheCode() throws IOException {
        try (InputStream in = getClass().getResourceAsStream("/ship_v1_sample.json")) {
            JsonObject golden = JsonParser.parseReader(new InputStreamReader(in, StandardCharsets.UTF_8)).getAsJsonObject();
            assertEquals(golden, ShipJson.toJson(sample(7.0, java.util.Arrays.asList(12.0, null, 30.5, null))));
        }
    }
}
