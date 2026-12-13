package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import org.junit.jupiter.api.Test;

class RavineGeometryTest {
    @Test
    void theJavaArithmeticMatchesTheNumbersPythonWroteDown() throws IOException {
        try (InputStream in = getClass().getResourceAsStream("/ravine_golden.json")) {
            JsonArray points = JsonParser.parseReader(new InputStreamReader(in, StandardCharsets.UTF_8)).getAsJsonArray();
            assertTrue(points.size() > 100);
            for (JsonElement element : points) {
                JsonObject point = element.getAsJsonObject();
                double x = point.get("x").getAsDouble();
                double z = point.get("z").getAsDouble();
                assertEquals(point.get("profile").getAsDouble(), WorldLayers.ravineProfile(x, z), 1e-9, "profile at " + x + ", " + z);
                double edge = Math.min(WorldLayers.ravineEdgeDistance(x, z), 1.0e9);
                assertEquals(point.get("edge").getAsDouble(), edge, 1e-6, "edge at " + x + ", " + z);
            }
        }
    }

    @Test
    void everySiteHasOneToThreeRavinesAndSitsInAChamberAtTheFloor() {
        int[][] degree = new int[43][43];
        for (int i = -20; i <= 20; i++) {
            for (int j = -20; j <= 20; j++) {
                int target = WorldLayers.ravineTarget(i, j);
                if (target == 0) {
                    continue;
                }
                degree[i + 20][j + 20]++;
                degree[i + 20 + (target == 1 ? 1 : 0)][j + 20 + (target == 2 ? 1 : 0)]++;
            }
        }
        for (int i = -18; i <= 18; i++) {
            for (int j = -18; j <= 18; j++) {
                if (WorldLayers.hasSite(i, j)) {
                    assertTrue(degree[i + 20][j + 20] >= 1 && degree[i + 20][j + 20] <= 3, "site " + i + ", " + j + " has " + degree[i + 20][j + 20]);
                    assertEquals(0.0, WorldLayers.ravineProfile(WorldLayers.siteX(i, j), WorldLayers.siteZ(i, j)), 1e-12);
                }
            }
        }
    }

    @Test
    void theChamberAndTheRavineHaveTheirFloorsWallsAndRims() {
        VentLayout.Site site = VentLayout.site(0, 0).orElseThrow();
        assertEquals(0.0, WorldLayers.ravineProfile(site.x() + WorldLayers.VENT_FLAT_RADIUS, site.z()), 1e-12);
        assertEquals(1.0, WorldLayers.ravineProfile(site.x() + WorldLayers.VENT_RIM_RADIUS + 1, site.z() - 400), 1e-12);
        assertTrue(WorldLayers.ravineProfile(site.x() + 55, site.z()) < 0.9, "the chamber's wall climbs from its floor");
        assertTrue(WorldLayers.nearRavine(site.x(), site.z(), 0));
        assertFalse(WorldLayers.nearRavine(0, 0, WorldLayers.RAVINE_STRUCTURE_CLEAR), "the start is nowhere near a ravine");
    }
}
