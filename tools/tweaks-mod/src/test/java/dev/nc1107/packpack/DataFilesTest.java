package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import org.junit.jupiter.api.Test;

class DataFilesTest {

    private static JsonObject resource(String path) throws IOException {
        try (InputStream in = DataFilesTest.class.getResourceAsStream(path)) {
            assertTrue(in != null, path + " is missing");
            return JsonParser.parseReader(new InputStreamReader(in, StandardCharsets.UTF_8)).getAsJsonObject();
        }
    }

    @Test
    void relicPlatingSetsAMassOnTheTag() throws IOException {
        JsonObject definition = resource("/data/packpack_tweaks/physics_block_properties/relic_plating.json");
        assertEquals("#packpack_tweaks:relic_plating", definition.get("selector").getAsString());
        // The number itself is tools/start_sub.py HULL_MASS, which tests/test_hull_model.py holds this file to.
        double mass = definition.getAsJsonObject("properties").get("sable:mass").getAsDouble();
        assertTrue(mass > 0.5 && mass <= 1.5, "sable:mass " + mass);
    }

    @Test
    void relicPlatingIsHullAndGlass() throws IOException {
        var values = resource("/data/packpack_tweaks/tags/block/relic_plating.json").getAsJsonArray("values");
        assertEquals(2, values.size());
        assertTrue(values.contains(new com.google.gson.JsonPrimitive("packpack_tweaks:relic_hull")));
        assertTrue(values.contains(new com.google.gson.JsonPrimitive("packpack_tweaks:relic_glass")));
    }

    @Test
    void theKeptBlocksAreOptionalSoAModUpdateCannotDropTheTag() throws IOException {
        var values = resource("/data/packpack_tweaks/tags/block/kept_blocks.json").getAsJsonArray("values");
        assertEquals(6, values.size());
        for (var value : values) {
            assertEquals(false, value.getAsJsonObject().get("required").getAsBoolean(), value.toString());
        }
    }

    @Test
    void createDrillsLeaveTheStartSubAndTheDomesAlone() throws IOException {
        var values = resource("/data/create/tags/block/non_breakable.json").getAsJsonArray("values");
        for (String id : new String[]{"dome_glass", "dome_airlock", "relic_hull", "relic_glass", "relic_door", "relic_hatch",
                "relic_shaft_seal", "relic_helm", "relic_battery", "relic_computer"}) {
            assertTrue(values.contains(new com.google.gson.JsonPrimitive("packpack_tweaks:" + id)), id);
        }
        assertEquals(10, values.size());
    }

    @Test
    void theLangKeysTheLaunchTheComputerAndARamNeedAreThere() throws IOException {
        JsonObject lang = resource("/assets/packpack_tweaks/lang/en_us.json");
        for (String key : new String[]{
                "item.packpack_tweaks.harpoon_gun", "item.packpack_tweaks.harpoon_gun.tooltip.use",
                "item.packpack_tweaks.harpoon_gun.tooltip.repair", "item.packpack_tweaks.harpoon_gun.tooltip.strike",
                "item.packpack_tweaks.harpoon_gun.tooltip.craft", "entity.packpack_tweaks.harpoon_bolt",
                "message.packpack_tweaks.helm.thruster_not_seated", "message.packpack_tweaks.helm.screw_incomplete",
                "message.packpack_tweaks.computer.reprint", "message.packpack_tweaks.computer.cooldown",
                "message.packpack_tweaks.airlock.locked", "message.packpack_tweaks.airlock.hold",
                "item.packpack_tweaks.council_bearing", "block.packpack_tweaks.relic_shaft_seal",
                "message.packpack_tweaks.ram.cracked", "message.packpack_tweaks.ram.gave_way"}) {
            assertTrue(lang.has(key), key);
        }
    }

    @Test
    void theFishTrapCatchesOnlyRawFishFromTheCodAndSalmonUp() throws IOException {
        var entries = resource("/data/packpack_tweaks/loot_table/gameplay/fish_trap.json")
                .getAsJsonArray("pools").get(0).getAsJsonObject().getAsJsonArray("entries");
        java.util.Set<String> names = new java.util.HashSet<>();
        for (var entry : entries) {
            names.add(entry.getAsJsonObject().get("name").getAsString());
            assertTrue(entry.getAsJsonObject().get("weight").getAsInt() > 0, entry.toString());
        }
        assertTrue(names.containsAll(java.util.List.of("minecraft:cod", "minecraft:salmon")), names.toString());
        assertTrue(names.stream().noneMatch(name -> name.contains("puffer") || name.contains("tropical")), names.toString());
    }

    @Test
    void kelpIsTheFishTrapsBaitAndTheTooltipAndTheBaitSlotSaySo() throws IOException {
        var bait = resource("/data/packpack_tweaks/tags/item/fish_trap_bait.json").getAsJsonArray("values");
        assertEquals(java.util.Set.of("minecraft:kelp", "minecraft:dried_kelp"),
                java.util.Set.copyOf(bait.asList().stream().map(com.google.gson.JsonElement::getAsString).toList()));
        JsonObject lang = resource("/assets/packpack_tweaks/lang/en_us.json");
        for (String key : new String[]{"block.packpack_tweaks.fish_trap.tooltip.bait", "container.packpack_tweaks.fish_trap.bait"}) {
            assertTrue(lang.get(key).getAsString().contains("kelp or dried kelp"), key);
        }
        assertTrue(lang.has("block.packpack_tweaks.fish_trap.tooltip"));
    }
}
