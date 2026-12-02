package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.Set;
import java.util.TreeSet;
import org.junit.jupiter.api.Test;

/** The contracts the mod shares with the e2e engine, read from the engine's own fixture files (build.gradle passes their directory). */
class HelmContractTest {

    private static JsonObject fixture(String name) throws IOException {
        String dir = System.getProperty("packpack.e2eFixtures");
        assertTrue(dir != null, "build.gradle sets packpack.e2eFixtures to tests/e2e/fixtures");
        Path path = Path.of(dir, name);
        assertTrue(Files.isRegularFile(path), path + " is missing");
        return JsonParser.parseString(Files.readString(path, StandardCharsets.UTF_8)).getAsJsonObject();
    }

    private static Set<String> keys(JsonObject object) {
        return new TreeSet<>(object.keySet());
    }

    @Test
    void theHelmNbtKeysAreTheOnesTheSchemaDescribes() throws IOException {
        JsonObject helm = fixture("ship_v1.schema.json").getAsJsonObject("$defs").getAsJsonObject("helm_nbt")
                .getAsJsonObject("properties");
        assertEquals(new TreeSet<>(NbtSubset.HELM), keys(helm));
        JsonObject governor = helm.getAsJsonObject("Governor").getAsJsonObject("properties");
        assertEquals(new TreeSet<>(NbtSubset.HELM_GOVERNOR), keys(governor));
        List<String> states = new ArrayList<>();
        governor.getAsJsonObject("State").getAsJsonArray("enum").forEach(e -> states.add(e.getAsString()));
        assertEquals(List.of("CLEAR", "LIMIT", "BRAKE", "OFF"), states);
        List<Double> steps = new ArrayList<>();
        governor.getAsJsonObject("Limit").getAsJsonArray("enum").forEach(e -> steps.add(e.getAsDouble()));
        assertEquals(HelmLaws.STEPS, steps.stream().sorted().toList(), "the drive steps are the ones the schema pins");
        assertEquals(NbtSubset.HELM, NbtSubset.NAMED.get("packpack_tweaks:relic_helm"));
    }

    @Test
    void aLoadedShipLineHasExactlyTheSchemasKeysInOrder() throws IOException {
        JsonArray required = fixture("ship_v1.schema.json").getAsJsonArray("oneOf").get(0).getAsJsonObject()
                .getAsJsonArray("required");
        List<String> names = new ArrayList<>();
        for (JsonElement name : required) {
            names.add(name.getAsString());
        }
        assertEquals(ShipJson.KEYS, names);
    }

    @Test
    void theGovernorCasesAreWhereTheHelmLawWillReadThem() throws IOException {
        JsonObject cases = fixture("governor_cases.json");
        assertEquals(2, cases.get("version").getAsInt());
        JsonArray list = cases.getAsJsonArray("cases");
        assertFalse(list.isEmpty());
        for (JsonElement element : list) {
            JsonObject c = element.getAsJsonObject();
            for (String key : new String[]{"name", "state", "input", "expect"}) {
                assertTrue(c.has(key), c + " lacks " + key);
            }
            for (String key : new String[]{"limit", "reason", "up_ticks"}) {
                assertTrue(c.getAsJsonObject("state").has(key) && c.getAsJsonObject("expect").has(key), c.get("name") + " lacks " + key);
            }
        }
    }
}
