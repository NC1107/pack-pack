package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertTrue;

import dev.nc1107.packpack.DomeCityBuildings.Building;
import dev.nc1107.packpack.DomeCityBuildings.Kind;
import java.util.HashSet;
import java.util.Set;
import java.util.stream.Stream;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.MethodSource;

class DomeCityWorkshopFurnitureTest {

    static Stream<String> domes() {
        return DomeCityPreview.sites().keySet().stream().sorted();
    }

    private static boolean air(String state) {
        return state == null || state.equals("minecraft:air") || state.startsWith("minecraft:light[");
    }

    private static boolean lamp(String id) {
        return id.equals("minecraft:lantern") || id.contains("lantern") || id.contains("candle_holder") || id.endsWith("steampunk_lamp");
    }

    @ParameterizedTest
    @MethodSource("domes")
    void theWorkshopIsAMachineShopLitByAmberLampsAndNothingFloats(String dome) {
        DomeCity.Plan plan = DomeCity.plan(DomeCityPreview.sites().get(dome));
        DomeCity.Canvas canvas = DomeCity.wholeDome(plan.site);
        plan.draw(canvas);
        for (Building b : plan.buildings) {
            if (b.kind != Kind.WORKSHOP) {
                continue;
            }
            int pieces = 0;
            int lamps = 0;
            Set<String> kinds = new HashSet<>();
            int top = plan.street + b.floors * DomeCity.STOREY;
            for (int p = b.rect.p0() + 1; p < b.rect.p1(); p++) {
                for (int q = b.rect.q0() + 1; q < b.rect.q1(); q++) {
                    for (int y = plan.street + 1; y < top; y++) {
                        int x = plan.frame.x(p, q);
                        int z = plan.frame.z(p, q);
                        String state = canvas.get(x, y, z);
                        if (air(state) || state.contains("ladder") || state.startsWith("minecraft:cobweb")) {
                            continue;
                        }
                        String id = state.split("\\[")[0];
                        if (!id.startsWith("minecraft:")) {
                            pieces++;
                            kinds.add(id);
                        }
                        if (lamp(id)) {
                            lamps++;
                            assertTrue(!id.contains("soul") && !id.contains("festive"), dome + ": cold or festive lamp " + id);
                        }
                        boolean supported = !air(canvas.get(x, y - 1, z)) || !air(canvas.get(x, y + 1, z))
                                || !air(canvas.get(x + 1, y, z)) || !air(canvas.get(x - 1, y, z))
                                || !air(canvas.get(x, y, z + 1)) || !air(canvas.get(x, y, z - 1));
                        assertTrue(supported, dome + ": " + id + " floats at " + x + "," + y + "," + z);
                    }
                }
            }
            assertTrue(pieces >= 15 && kinds.size() >= 6, dome + ": the workshop has " + pieces + " pieces of " + kinds);
            assertTrue(lamps >= 3, dome + ": the workshop has " + lamps + " lamps");
            assertTrue(kinds.stream().anyMatch(k -> k.startsWith("createdeco:")) && kinds.stream().anyMatch(k -> k.startsWith("cluttered:")),
                    dome + ": the workshop uses no industrial pieces " + kinds);
        }
    }
}
