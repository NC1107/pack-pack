package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.util.stream.Stream;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.MethodSource;

/** The streets and the plaza: macaw's lamps for posts, benches, lit signs, awnings, stalls, and nothing floating. */
class DomeCityStreetFurnitureTest {

    static Stream<String> domes() {
        return DomeCityPreview.sites().keySet().stream().sorted();
    }

    private static DomeCity.Plan plan(String dome) {
        return DomeCity.plan(DomeCityPreview.sites().get(dome));
    }

    private static DomeCity.Canvas drawn(DomeCity.Plan plan) {
        DomeCity.Canvas canvas = DomeCity.wholeDome(plan.site);
        plan.draw(canvas);
        return canvas;
    }

    private static long count(DomeCity.Canvas c, String prefix) {
        long n = 0;
        for (String state : c.states) {
            if (state != null && state.startsWith(prefix)) {
                n++;
            }
        }
        return n;
    }

    private static boolean solid(DomeCity.Canvas c, int x, int y, int z) {
        String state = c.get(x, y, z);
        return state != null && !state.equals("minecraft:air") && !state.startsWith("minecraft:light[");
    }

    @ParameterizedTest
    @MethodSource("domes")
    void everyLampPostIsAWarmMacawStreetLamp(String dome) {
        DomeCity.Plan plan = plan(dome);
        DomeCity.Canvas c = drawn(plan);
        DomeCity.Painter g = new DomeCity.Painter(c, plan.frame, plan.street);
        int lamps = plan.landmarks.get("lamps")[0];
        assertTrue(lamps > 5, dome + ": only " + lamps + " lamp sites");
        for (int[] site : DomeCityProps.lampSites(plan)) {
            String head = g.get(site[0], plan.street + 4, site[1]);
            assertTrue(head != null && head.startsWith("mcwlights:") && head.contains("street_lamp[part=top"),
                    dome + ": lamp site " + site[0] + "," + site[1] + " holds " + head);
            assertTrue(head.contains("lit=true"));
        }
        assertTrue(DomeCityStreet.LAMP.startsWith("mcwlights:") && !DomeCityStreet.LAMP.contains("soul"));
        int fountainTop = c.get(plan.frame.x(DomeCityProps.fountainP(plan), 0), plan.street + 4, plan.frame.z(DomeCityProps.fountainP(plan), 0)) == null ? 0 : 1;
        assertEquals(1, fountainTop);
        assertTrue(g.get(DomeCityProps.fountainP(plan), plan.street + 4, 0).startsWith("mcwlights:bell_lantern"), dome + ": the fountain's crown is a warm lantern");
        assertEquals(0, count(c, "mcwlights:soul_"), dome + ": no soul (blue) lamps");
    }

    @ParameterizedTest
    @MethodSource("domes")
    void theStreetsHaveBenchesSignsAwningsAndStalls(String dome) {
        DomeCity.Canvas c = drawn(plan(dome));
        assertTrue(count(c, "handcrafted:dark_oak_bench") >= 5, dome + ": benches");
        assertTrue(count(c, "minecraft:spruce_wall_sign") >= 8, dome + ": signs " + count(c, "minecraft:spruce_wall_sign"));
        assertTrue(count(c, "mcwlights:") > 100, dome + ": lamps and lanterns");
        assertTrue(count(c, "dustydecorations:") >= 6, dome + ": awnings and stall goods");
        assertTrue(count(c, "mcwlights:tavern_wall_lantern") + count(c, "mcwlights:wall_lantern")
                + count(c, "mcwlights:covered_wall_lantern") >= 4, dome + ": wall lanterns beside doors");
        assertTrue(count(c, "minecraft:composter") >= 1, dome + ": bins");
    }

    private static boolean hangsFromChain(DomeCity.Canvas c, int x, int y, int z) {
        String above = c.get(x, y + 1, z);
        return above != null && above.startsWith("minecraft:chain");
    }

    /** Every street piece stands on something: posts and seats on the ground, wall pieces and awnings against a wall or post. */
    @ParameterizedTest
    @MethodSource("domes")
    void nothingInTheStreetFloats(String dome) {
        DomeCity.Canvas c = drawn(plan(dome));
        int[][] sides = {{1, 0}, {-1, 0}, {0, 1}, {0, -1}};
        for (int y = c.y0; y < c.y0 + c.sizeY; y++) {
            for (int x = c.x0; x < c.x0 + c.sizeX; x++) {
                for (int z = c.z0; z < c.z0 + c.sizeZ; z++) {
                    String state = c.get(x, y, z);
                    if (state == null) {
                        continue;
                    }
                    boolean hung = state.contains("wall_lantern[") || state.contains("_awning[") || state.contains("_wall_sign[")
                            || state.startsWith("mcwlights:tavern_lantern[hanging=true");
                    boolean stood = !state.contains("hanging=true") && (state.startsWith("handcrafted:dark_oak_bench") || state.startsWith("minecraft:composter")
                            || state.startsWith("minecraft:potted_") && !hangsFromChain(c, x, y, z) || state.startsWith("mcwlights:covered_lantern")
                            || state.startsWith("mcwlights:bell_lantern") || state.startsWith("dustydecorations:wicker_basket")
                            || state.startsWith("dustydecorations:vintage_cash_register")
                            || state.startsWith("dustydecorations:coiled_rope") || state.startsWith("dustydecorations:burlap_sack"));
                    boolean post = state.contains("street_lamp[part=");
                    if (stood || post && !state.contains("part=bottom") || state.startsWith("mcwlights:") && state.contains("street_lamp[part=bottom")) {
                        assertTrue(solid(c, x, y - 1, z), dome + ": " + state + " floats at " + x + "," + y + "," + z);
                    }
                    if (hung) {
                        boolean held = solid(c, x, y - 1, z) || solid(c, x, y + 1, z);
                        for (int[] side : sides) {
                            held |= solid(c, x + side[0], y, z + side[1]);
                        }
                        assertTrue(held, dome + ": " + state + " hangs on nothing at " + x + "," + y + "," + z);
                    }
                }
            }
        }
    }
}
