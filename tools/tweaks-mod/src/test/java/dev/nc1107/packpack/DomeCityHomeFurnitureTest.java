package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertTrue;

import dev.nc1107.packpack.DomeCityBuildings.Building;
import dev.nc1107.packpack.DomeCityBuildings.Kind;
import java.util.HashSet;
import java.util.Set;
import java.util.regex.Pattern;
import java.util.stream.Stream;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.MethodSource;

class DomeCityHomeFurnitureTest {

    private static final Pattern BED = Pattern.compile("^(minecraft:[a-z_]+_bed|handcrafted:[a-z_]+_fancy_bed)\\[");
    private static final Pattern SEAT = Pattern.compile("^[a-z_]+:[a-z_]*(chair|couch|bench|stool|sofa)[a-z_]*(\\[|$)");
    private static final Pattern TABLE = Pattern.compile("^handcrafted:[a-z_]+_(table|desk)\\[");

    static Stream<String> domes() {
        return DomeCityPreview.sites().keySet().stream().sorted();
    }

    private static boolean air(String state) {
        return state == null || state.equals("minecraft:air") || state.startsWith("minecraft:light[");
    }

    private static String id(String state) {
        int bracket = state.indexOf('[');
        return bracket < 0 ? state : state.substring(0, bracket);
    }

    /** Every home sleeps, seats and feeds a family under at least three lamps. */
    @ParameterizedTest
    @MethodSource("domes")
    void everyHomeHasABedASeatATableAndLamps(String dome) {
        DomeCity.Plan plan = DomeCity.plan(DomeCityPreview.sites().get(dome));
        DomeCity.Canvas canvas = DomeCity.wholeDome(plan.site);
        plan.draw(canvas);
        int homes = 0;
        for (Building b : plan.buildings) {
            if (b.kind != Kind.HOME) {
                continue;
            }
            homes++;
            boolean bed = false;
            boolean seat = false;
            boolean table = false;
            int lamps = 0;
            for (int p = b.rect.p0() + 1; p < b.rect.p1(); p++) {
                for (int q = b.rect.q0() + 1; q < b.rect.q1(); q++) {
                    for (int y = plan.street + 1; y < b.top(); y++) {
                        String state = canvas.get(plan.frame.x(p, q), y, plan.frame.z(p, q));
                        if (air(state)) {
                            continue;
                        }
                        bed |= BED.matcher(state).find();
                        seat |= SEAT.matcher(state).find();
                        table |= TABLE.matcher(state).find();
                        if (DomeCityRoomsHome.LAMPS.contains(id(state))) {
                            lamps++;
                        }
                    }
                }
            }
            String where = dome + ": the home at " + b.rect;
            assertTrue(bed, where + " has no bed");
            assertTrue(seat, where + " has nothing to sit on");
            assertTrue(table, where + " has no table");
            assertTrue(lamps >= 3, where + " has only " + lamps + " lamps");
        }
        assertTrue(homes > 0, dome + " has no homes");
    }

    /** Nothing in a home hangs in the air: each block has a neighbour, and what stands on the floor has floor under it. */
    @ParameterizedTest
    @MethodSource("domes")
    void nothingInAHomeFloats(String dome) {
        DomeCity.Plan plan = DomeCity.plan(DomeCityPreview.sites().get(dome));
        DomeCity.Canvas canvas = DomeCity.wholeDome(plan.site);
        plan.draw(canvas);
        for (Building b : plan.buildings) {
            if (b.kind != Kind.HOME) {
                continue;
            }
            for (int storey = 0; storey < b.floors; storey++) {
                int floorY = plan.street + storey * DomeCity.STOREY;
                for (int p = b.rect.p0() + 1; p < b.rect.p1(); p++) {
                    for (int q = b.rect.q0() + 1; q < b.rect.q1(); q++) {
                        for (int y = floorY + 1; y <= floorY + DomeCity.STOREY - 1; y++) {
                            int x = plan.frame.x(p, q);
                            int z = plan.frame.z(p, q);
                            String state = canvas.get(x, y, z);
                            if (air(state)) {
                                continue;
                            }
                            String where = dome + ": " + state + " in the home at " + b.rect + ", storey " + storey + ", y " + y;
                            Set<String> around = new HashSet<>();
                            around.add(canvas.get(x, y - 1, z));
                            around.add(canvas.get(x, y + 1, z));
                            around.add(canvas.get(x + 1, y, z));
                            around.add(canvas.get(x - 1, y, z));
                            around.add(canvas.get(x, y, z + 1));
                            around.add(canvas.get(x, y, z - 1));
                            assertTrue(around.stream().anyMatch(s -> !air(s)), where + " floats");
                            if (y == floorY + 1) {
                                assertTrue(!air(canvas.get(x, y - 1, z)), where + " has no floor under it");
                            }
                        }
                    }
                }
            }
        }
    }
}
