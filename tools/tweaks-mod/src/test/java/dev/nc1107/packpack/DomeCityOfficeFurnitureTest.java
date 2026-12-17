package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertTrue;

import dev.nc1107.packpack.DomeCityBuildings.Building;
import java.util.List;
import java.util.stream.Stream;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.MethodSource;

class DomeCityOfficeFurnitureTest {

    static Stream<String> domes() {
        return DomeCityPreview.sites().keySet().stream().sorted();
    }

    private static boolean air(String state) {
        return state == null || state.equals("minecraft:air") || state.startsWith("minecraft:light[");
    }

    private static boolean any(String state, String... words) {
        for (String word : words) {
            if (state.contains(word)) {
                return true;
            }
        }
        return false;
    }

    @ParameterizedTest
    @MethodSource("domes")
    void everyOfficeHasDesksSeatsStorageAndLampsAndNothingFloats(String dome) {
        DomeCity.Plan plan = DomeCity.plan(DomeCityPreview.sites().get(dome));
        DomeCity.Canvas canvas = DomeCity.wholeDome(plan.site);
        plan.draw(canvas);
        List<Building> offices = plan.buildings.stream().filter(b -> b.kind == DomeCityBuildings.Kind.OFFICE).toList();
        assertTrue(!offices.isEmpty(), dome + " has no office");
        for (Building b : offices) {
            int desks = 0;
            int seats = 0;
            int storage = 0;
            int lights = 0;
            for (int p = b.rect.p0() + 1; p < b.rect.p1(); p++) {
                for (int q = b.rect.q0() + 1; q < b.rect.q1(); q++) {
                    int x = plan.frame.x(p, q);
                    int z = plan.frame.z(p, q);
                    for (int y = plan.street + 1; y <= b.top(); y++) {
                        String state = canvas.get(x, y, z);
                        if (air(state)) {
                            continue;
                        }
                        boolean standing = any(state, "_desk", "_table", "_counter", "_chair", "_drawer", "_cupboard", "bookshelf",
                                "_nightstand", "candle_holder", "steampunk_lamp", "filing_box", "paper_pile", "stack_of_books");
                        if (state.startsWith("minecraft:") && !state.startsWith("minecraft:bookshelf")) {
                            standing = false;
                        }
                        if (standing) {
                            assertTrue(!air(canvas.get(x, y - 1, z)), dome + ": " + state + " floats at " + x + " " + y + " " + z);
                        }
                        if (state.contains("tavern_lantern") && state.contains("hanging=true")) {
                            assertTrue(!air(canvas.get(x, y + 1, z)), dome + ": a lantern hangs from nothing at " + x + " " + y + " " + z);
                        }
                        if (any(state, "_desk", "_table", "_counter")) {
                            desks++;
                        }
                        if (any(state, "_chair", "_stool")) {
                            seats++;
                        }
                        if (any(state, "_drawer", "_cupboard", "bookshelf", "filing_box")) {
                            storage++;
                        }
                        if (any(state, "tavern_lantern", "tavern_wall_lantern", "steampunk_lamp", "candle_holder")) {
                            lights++;
                        }
                    }
                }
            }
            String what = dome + ": office at " + b.rect + " has " + desks + " desks, " + seats + " seats, " + storage + " storage, " + lights + " lights";
            assertTrue(desks >= 3 && seats >= 4 && storage >= 1 && lights >= 3, what);
        }
    }
}
