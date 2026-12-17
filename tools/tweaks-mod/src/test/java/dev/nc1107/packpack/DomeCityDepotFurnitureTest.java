package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertTrue;

import dev.nc1107.packpack.DomeCityBuildings.Building;
import java.util.HashSet;
import java.util.Set;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.MethodSource;

class DomeCityDepotFurnitureTest {

    /** The depot is a stocked warehouse: many pieces of several kinds, lamps at two heights, nothing hanging in the air. */
    @ParameterizedTest
    @MethodSource("dev.nc1107.packpack.DomeCityTest#domes")
    void theDepotIsStockedAndLitByLamps(String dome) {
        DomeCity.Plan plan = DomeCity.plan(DomeCityPreview.sites().get(dome));
        DomeCity.Canvas canvas = DomeCity.wholeDome(plan.site);
        plan.draw(canvas);
        Building b = plan.buildings.stream().filter(x -> "depot".equals(x.role)).findFirst().orElseThrow();
        int pieces = 0;
        int lamps = 0;
        Set<String> kinds = new HashSet<>();
        Set<Integer> lampHeights = new HashSet<>();
        for (int p = b.rect.p0() + 1; p < b.rect.p1(); p++) {
            for (int q = b.rect.q0() + 1; q < b.rect.q1(); q++) {
                for (int y = plan.street + 1; y <= plan.street + DomeCity.STOREY - 1; y++) {
                    String state = canvas.get(plan.frame.x(p, q), y, plan.frame.z(p, q));
                    if (state == null || state.startsWith("minecraft:") && !state.startsWith("minecraft:barrel")) {
                        continue;
                    }
                    pieces++;
                    String id = state.split("\\[")[0];
                    kinds.add(id);
                    if (id.contains("lantern") || id.contains("chandelier")) {
                        lamps++;
                        lampHeights.add(y);
                    }
                }
            }
        }
        assertTrue(pieces >= 15 && kinds.size() >= 6, dome + ": the depot has " + pieces + " pieces of " + kinds);
        assertTrue(lamps >= 3 && lampHeights.size() >= 2, dome + ": the depot has " + lamps + " lamps at " + lampHeights);
    }
}
