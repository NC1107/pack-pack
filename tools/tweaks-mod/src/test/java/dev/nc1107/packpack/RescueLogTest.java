package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;
import org.junit.jupiter.api.Test;

class RescueLogTest {
    private static final String SHIP = "aa0a925d-9ebf-4688-aecb-63d15d28c25e";

    private static RescueLog.Entry entry(String mode, String trigger, String action) {
        return new RescueLog.Entry(2400, "Agent1", mode, trigger, action, new double[]{10.5, -14, 3.5}, 200, 300, 20f, false, null, null,
                null, null, null, "");
    }

    private static List<String> fixtureLines() throws IOException {
        String dir = System.getProperty("packpack.e2eFixtures");
        assertTrue(dir != null, "build.gradle sets packpack.e2eFixtures to tests/e2e/fixtures");
        return Files.readAllLines(Path.of(dir, "pprescue_lines.log")).stream().map(l -> l.substring(l.indexOf(RescueLog.PREFIX))).toList();
    }

    @Test
    void aLineIsThePrefixAndOneJsonObjectWithEveryField() {
        String line = RescueLog.line(entry("act", "pressure", "trigger"));
        assertTrue(line.startsWith("PPRESCUE {"));
        JsonObject json = JsonParser.parseString(line.substring(RescueLog.PREFIX.length())).getAsJsonObject();
        for (String key : List.of("tick", "player", "mode", "trigger", "action", "pos", "depth", "air", "health", "sealed", "vehicle",
                "ship", "anchor", "anchor_ship", "dest", "detail")) {
            assertTrue(json.has(key), key);
        }
        assertEquals(3, json.getAsJsonArray("pos").size());
        assertEquals("none", json.get("ship").getAsString());
        assertFalse(line.contains("\n"));
    }

    @Test
    void theLinesTheHarnessParsesAreTheLinesTheModWrites() throws IOException {
        RescueLog.Entry teleport = new RescueLog.Entry(2401, "Agent1", "act", "depth", "teleport", new double[]{10.5, -14, 3.5}, 200, 300,
                20f, false, null, SHIP, "remembered_ship", SHIP, new double[]{1012.5, -90, 2001.5}, "");
        RescueLog.Entry died = new RescueLog.Entry(3000, "Agent1", "observe_only", "depth", "died", new double[]{10.5, -14, 3.5}, 200, 280,
                0f, false, "create:seat", null, null, null, null, "crushed");
        List<String> expected = List.of(RescueLog.line(entry("act", "pressure", "trigger")), RescueLog.line(teleport),
                RescueLog.line(entry("observe_only", "depth", "observe_only")), RescueLog.line(died));
        assertEquals(expected, fixtureLines(), "tests/e2e/fixtures/pprescue_lines.log is what tools/e2e/rescue.py is tested on");
    }
}
