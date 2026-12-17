package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.junit.jupiter.api.Assumptions.assumeTrue;

import dev.nc1107.packpack.DomeCityBuildings.Building;
import dev.nc1107.packpack.DomeCityBuildings.Kind;
import java.util.HashSet;
import java.util.List;
import java.util.Set;
import java.util.stream.Stream;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.MethodSource;

class DomeCityPumphouseFurnitureTest {

    private static final List<String> LIGHTS = List.of("lantern", "lamp", "candle", "sconce", "chandelier");
    private static final List<String> ON_THE_WALL = List.of("placard", "clock_block", "notice_board", "wall_lantern", "wall_sconce");

    static Stream<String> domes() {
        return DomeCityPreview.sites().keySet().stream().sorted();
    }

    private static boolean solid(String state) {
        return state != null && !state.equals("minecraft:air") && !state.startsWith("minecraft:light[");
    }

    @ParameterizedTest
    @MethodSource("domes")
    void thePumphouseIsDressedAndItsPumpsAreUntouched(String dome) {
        DomeCity.Plan plan = DomeCity.plan(DomeCityPreview.sites().get(dome));
        DomeCity.Canvas canvas = DomeCity.wholeDome(plan.site);
        plan.draw(canvas);
        List<Building> houses = plan.buildings.stream().filter(b -> b.kind == Kind.PUMPHOUSE).toList();
        assumeTrue(!houses.isEmpty(), dome + " has no pumphouse");
        for (Building b : houses) {
            int pieces = 0;
            Set<String> kinds = new HashSet<>();
            Set<Integer> lightHeights = new HashSet<>();
            Set<String> lightKinds = new HashSet<>();
            for (int p = b.rect.p0() + 1; p < b.rect.p1(); p++) {
                for (int q = b.rect.q0() + 1; q < b.rect.q1(); q++) {
                    int x = plan.frame.x(p, q);
                    int z = plan.frame.z(p, q);
                    for (int y = plan.street + 1; y <= plan.street + 4; y++) {
                        String state = canvas.get(x, y, z);
                        if (state == null || state.startsWith("minecraft:")) {
                            continue;
                        }
                        String id = state.split("\\[")[0];
                        if (LIGHTS.stream().anyMatch(id::contains)) {
                            lightHeights.add(y);
                            lightKinds.add(id);
                        }
                        if (y > plan.street + 2) {
                            continue;
                        }
                        pieces++;
                        kinds.add(id);
                        boolean wallMounted = ON_THE_WALL.stream().anyMatch(id::contains);
                        assertTrue(wallMounted || solid(canvas.get(x, y - 1, z)), dome + ": " + id + " floats at " + y);
                    }
                    String low = canvas.get(x, plan.street + 1, z);
                    if (low != null && low.startsWith("minecraft:oxidized_copper")) {
                        assertEquals("minecraft:waxed_copper_grate", canvas.get(x, plan.street + 2, z), dome + ": pump ring changed");
                        assertEquals("minecraft:oxidized_copper", canvas.get(x, plan.street + 3, z), dome + ": pump tank changed");
                    }
                }
            }
            assertTrue(pieces >= 8 && kinds.size() >= 4, dome + ": the pumphouse has " + pieces + " pieces of " + kinds);
            assertTrue(lightKinds.size() >= 2 && lightHeights.size() >= 2, dome + ": lights " + lightKinds + " at " + lightHeights);
        }
    }
}
