package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertArrayEquals;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertTrue;

import dev.nc1107.packpack.DomeCityBuildings.Building;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.stream.Stream;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.MethodSource;

class DomeCityTest {

    static Stream<String> domes() {
        return DomeCityPreview.sites().keySet().stream().sorted();
    }

    private static DomeCity.Site site(String name) {
        return DomeCityPreview.sites().get(name);
    }

    private static DomeCity.Canvas drawn(DomeCity.Plan plan) {
        DomeCity.Canvas canvas = DomeCity.wholeDome(plan.site);
        plan.draw(canvas);
        return canvas;
    }

    private static boolean air(String state) {
        return state == null || state.equals("minecraft:air") || state.startsWith("minecraft:light[");
    }

    @ParameterizedTest
    @MethodSource("domes")
    void everyBuildingStandsUnderTheGlassWithRoomToSpare(String dome) {
        DomeCity.Plan plan = DomeCity.plan(site(dome));
        assertTrue(plan.buildings.size() >= 20, dome + " has " + plan.buildings.size() + " buildings");
        for (Building b : plan.buildings) {
            // The parapet is a block over the roof.
            int top = b.top() + 1;
            assertTrue(top <= plan.ceilingAt(b.rect.reach()), dome + ": a building at " + b.rect + " reaches " + top);
            assertTrue(b.rect.reach() < plan.radius - 3, dome + ": a building at " + b.rect + " is against the glass");
        }
    }

    @ParameterizedTest
    @MethodSource("domes")
    void buildingsDoNotOverlapEachOtherTheHallOrTheStreets(String dome) {
        DomeCity.Plan plan = DomeCity.plan(site(dome));
        List<Building> all = plan.buildings;
        for (int i = 0; i < all.size(); i++) {
            for (int j = i + 1; j < all.size(); j++) {
                assertFalse(all.get(i).rect.overlaps(all.get(j).rect, 0), dome + ": " + all.get(i).rect + " and " + all.get(j).rect);
            }
            assertFalse(all.get(i).rect.overlaps(plan.plaza, 0), dome + ": " + all.get(i).rect + " is on the plaza");
            String ground = plan.groundAt((all.get(i).rect.p0() + all.get(i).rect.p1()) / 2, (all.get(i).rect.q0() + all.get(i).rect.q1()) / 2);
            assertTrue(ground == null || ground.equals("verge"), dome + ": " + all.get(i).rect + " stands on " + ground);
        }
    }

    /** From the airlock's mouth a player walks straight down Council Way onto the plaza and to the spire's arcade. */
    @ParameterizedTest
    @MethodSource("domes")
    void councilWayIsOpenFromTheAirlockToTheSpire(String dome) {
        DomeCity.Plan plan = DomeCity.plan(site(dome));
        DomeCity.Canvas canvas = drawn(plan);
        for (int p = plan.mouthP(); p >= plan.spire.p1() + 1; p--) {
            int x = plan.frame.x(p, plan.doorQ);
            int z = plan.frame.z(p, plan.doorQ);
            assertFalse(air(canvas.get(x, plan.street, z)), dome + ": no ground under Council Way at p " + p);
            for (int y = plan.street + 1; y <= plan.street + 2; y++) {
                assertTrue(air(canvas.get(x, y, z)), dome + ": Council Way blocked at p " + p + " by " + canvas.get(x, y, z));
            }
        }
    }

    @ParameterizedTest
    @MethodSource("domes")
    void theAirlockTubeIsNeverDrawnOver(String dome) {
        DomeCity.Site site = site(dome);
        DomeCity.Plan plan = DomeCity.plan(site);
        DomeCity.Canvas canvas = drawn(plan);
        for (int depth = 0; depth < DomeCity.AIRLOCK_DEPTH; depth++) {
            for (int across = -1; across <= 1; across++) {
                for (int up = -1; up <= 4; up++) {
                    int x = plan.frame.x(plan.doorP - depth, plan.doorQ + across);
                    int z = plan.frame.z(plan.doorP - depth, plan.doorQ + across);
                    assertNull(canvas.get(x, site.cy() + up, z), dome + ": drew into the airlock tube at depth " + depth);
                }
            }
        }
    }

    /**
     * Nothing hangs in the air: every block over the street joins the ground through other blocks, as Lost Cities'
     * own pass demands of its ruins (lanterns under ceilings and cobwebs in corners count, light blocks do not).
     */
    @ParameterizedTest
    @MethodSource("domes")
    void nothingFloats(String dome) {
        DomeCity.Plan plan = DomeCity.plan(site(dome));
        DomeCity.Canvas c = drawn(plan);
        int n = c.states.length;
        boolean[] held = new boolean[n];
        ArrayDeque<Integer> queue = new ArrayDeque<>();
        int streetLayer = plan.street - c.y0;
        for (int i = 0; i < n; i++) {
            int y = i / (c.sizeX * c.sizeZ);
            if (y <= streetLayer && !air(c.states[i])) {
                held[i] = true;
                queue.add(i);
            }
        }
        int[] steps = {1, -1, c.sizeX, -c.sizeX, c.sizeX * c.sizeZ, -c.sizeX * c.sizeZ};
        while (!queue.isEmpty()) {
            int i = queue.poll();
            for (int step : steps) {
                int j = i + step;
                if (j < 0 || j >= n || held[j] || air(c.states[j])) {
                    continue;
                }
                if ((step == 1 && j % c.sizeX == 0) || (step == -1 && i % c.sizeX == 0)) {
                    continue;
                }
                held[j] = true;
                queue.add(j);
            }
        }
        List<String> floating = new ArrayList<>();
        for (int i = 0; i < n; i++) {
            if (!held[i] && !air(c.states[i])) {
                int x = i % c.sizeX + c.x0;
                int z = (i / c.sizeX) % c.sizeZ + c.z0;
                int y = i / (c.sizeX * c.sizeZ) + c.y0;
                floating.add(c.states[i] + " at " + x + " " + y + " " + z);
            }
        }
        assertTrue(floating.isEmpty(), dome + ": " + floating.size() + " floating, e.g. " + floating.stream().limit(5).toList());
    }

    /**
     * Every chunk drawn on its own gets the same blocks as the same columns of the whole dome: chunks agree at their
     * edges. The game draws the city a chunk at a time, so a piece that rolls its furniture differently when only part
     * of it is on the canvas comes out as two different rooms run into each other across a chunk border.
     */
    private static final Map<String, DomeCity.Site> MANY = DomeCitySites.many();

    static Stream<String> manyDomes() {
        return MANY.keySet().stream();
    }

    @ParameterizedTest
    @MethodSource("manyDomes")
    void everyChunkDrawsTheSameAsTheWholeDome(String dome) {
        DomeCity.Site site = MANY.get(dome);
        DomeCity.Plan plan = DomeCity.plan(site);
        DomeCity.Canvas whole = drawn(plan);
        List<String> differ = new ArrayList<>();
        for (int cx = whole.x0 >> 4; cx <= (whole.x0 + whole.sizeX - 1) >> 4; cx++) {
            for (int cz = whole.z0 >> 4; cz <= (whole.z0 + whole.sizeZ - 1) >> 4; cz++) {
                DomeCity.Canvas part = new DomeCity.Canvas(cx << 4, whole.y0, cz << 4, 16, whole.sizeY, 16);
                DomeCity.plan(site).draw(part);
                String first = firstDifference(whole, part);
                if (first != null) {
                    differ.add("chunk " + cx + "," + cz + " " + first);
                }
            }
        }
        assertTrue(differ.isEmpty(), dome + ": " + differ.size() + " chunks differ from the whole dome, e.g. " + differ.stream().limit(5).toList());
    }

    private static String firstDifference(DomeCity.Canvas whole, DomeCity.Canvas part) {
        for (int x = part.x0; x < part.x0 + part.sizeX; x++) {
            for (int z = part.z0; z < part.z0 + part.sizeZ; z++) {
                for (int y = part.y0; y < part.y0 + part.sizeY; y++) {
                    String expected = whole.get(x, y, z);
                    String got = part.get(x, y, z);
                    if (expected == null ? got != null : !expected.equals(got)) {
                        return "at " + x + " " + y + " " + z + ": " + got + " where the whole dome has " + expected;
                    }
                }
            }
        }
        return null;
    }

    @ParameterizedTest
    @MethodSource("domes")
    void theStoryPlacesAndTheLootAreThere(String dome) {
        DomeCity.Plan plan = DomeCity.plan(site(dome));
        for (String place : List.of("council_hall", "spire", "council_records", "depot", "clinic", "archive", "home", "works_yard", "fountain")) {
            assertNotNull(plan.landmarks.get(place), dome + " has no " + place);
        }
        DomeCity.Canvas canvas = drawn(plan);
        long chests = canvas.extras.values().stream().filter(e -> DomeCity.CITY_LOOT.equals(e.lootTable())).count();
        if (dome.equals("benchmark")) {
            assertEquals(6, chests, dome + " loot chests");
        }
        assertTrue(chests >= 4 && chests <= 6, dome + " has " + chests + " loot chests");
        assertTrue(canvas.extras.values().stream().anyMatch(e -> e.title() != null), dome + " has no minutes on the dais");
    }

    /**
     * Every loot table the plan rolls is on a chest or a barrel that is still there once the whole city is drawn: a
     * room that lays its rugs over what it did not put down itself once covered the archive's chest with carpet.
     */
    @ParameterizedTest
    @MethodSource("manyDomes")
    void everyLootTableIsOnAContainer(String dome) {
        DomeCity.Plan plan = DomeCity.plan(MANY.get(dome));
        DomeCity.Canvas canvas = drawn(plan);
        List<String> lost = new ArrayList<>();
        for (Map.Entry<Long, DomeCity.Extra> entry : canvas.extras.entrySet()) {
            if (entry.getValue().lootTable() == null) {
                continue;
            }
            int[] at = DomeCity.Canvas.unpack(entry.getKey());
            String state = canvas.get(at[0], at[1], at[2]);
            if (state == null || !(state.startsWith("minecraft:chest") || state.startsWith("minecraft:barrel"))) {
                lost.add(at[0] + " " + at[1] + " " + at[2] + " holds " + state);
            }
        }
        assertTrue(lost.isEmpty(), dome + ": loot on no container " + lost);
    }

    /** The works yard stays open, level and dry, room for a player's own machines (the steam age is built in the dome). */
    @ParameterizedTest
    @MethodSource("domes")
    void theWorksYardIsOpenLevelGround(String dome) {
        DomeCity.Plan plan = DomeCity.plan(site(dome));
        DomeCity.Canvas canvas = drawn(plan);
        Building yard = plan.buildings.stream().filter(b -> "yard".equals(b.role)).findFirst().orElseThrow();
        int open = 0;
        for (int p = yard.rect.p0() + 1; p < yard.rect.p1(); p++) {
            for (int q = yard.rect.q0() + 1; q < yard.rect.q1(); q++) {
                int x = plan.frame.x(p, q);
                int z = plan.frame.z(p, q);
                assertFalse(air(canvas.get(x, plan.street, z)));
                if (air(canvas.get(x, plan.street + 1, z)) && air(canvas.get(x, plan.street + 2, z))) {
                    open++;
                }
            }
        }
        assertTrue(open >= 25, dome + ": the yard has " + open + " open cells");
    }

    @ParameterizedTest
    @MethodSource("domes")
    void thePlanIsTheSameEveryTime(String dome) {
        DomeCity.Canvas a = drawn(DomeCity.plan(site(dome)));
        DomeCity.Canvas b = drawn(DomeCity.plan(site(dome)));
        assertArrayEquals(a.states, b.states);
        assertEquals(a.extras, b.extras);
    }

    @ParameterizedTest
    @MethodSource("domes")
    void theFrameTurnsTheDoorOntoTheBackSide(String dome) {
        DomeCity.Plan plan = DomeCity.plan(site(dome));
        assertTrue(plan.doorQ < 0, dome + ": door at q " + plan.doorQ);
        assertTrue(plan.doorP > plan.radius - 10, dome + ": door at p " + plan.doorP);
        Map<String, int[]> marks = plan.landmarks;
        assertEquals(plan.doorQ, marks.get("spire")[1]);
    }

    /**
     * No daylight reaches under the sea, so the streets live on the city's own light. Measured the way block light
     * spreads, one level a block through air, from the invisible lights alone (the lamps only add to it).
     */
    @ParameterizedTest
    @MethodSource("domes")
    void theStreetsAreLitEnoughToWalk(String dome) {
        DomeCity.Plan plan = DomeCity.plan(site(dome));
        DomeCity.Canvas c = drawn(plan);
        int layer = c.sizeX * c.sizeZ;
        int[] level = new int[c.states.length];
        ArrayDeque<Integer> queue = new ArrayDeque<>();
        for (int i = 0; i < c.states.length; i++) {
            String state = c.states[i];
            if (state != null && state.startsWith("minecraft:light[level=")) {
                level[i] = Integer.parseInt(state.substring("minecraft:light[level=".length(), state.length() - 1));
                queue.add(i);
            }
        }
        int[] steps = {1, -1, c.sizeX, -c.sizeX, layer, -layer};
        while (!queue.isEmpty()) {
            int i = queue.poll();
            for (int step : steps) {
                int j = i + step;
                boolean wraps = (step == 1 && j % c.sizeX == 0) || (step == -1 && i % c.sizeX == 0);
                if (j < 0 || j >= level.length || wraps || !"minecraft:air".equals(c.states[j]) || level[j] >= level[i] - 1) {
                    continue;
                }
                level[j] = level[i] - 1;
                queue.add(j);
            }
        }
        int open = 0;
        int dim = 0;
        int feet = plan.street + 1 - c.y0;
        for (int x = 0; x < c.sizeX; x++) {
            for (int z = 0; z < c.sizeZ; z++) {
                int i = feet * layer + z * c.sizeX + x;
                boolean outdoors = true;
                for (int y = feet; y < c.sizeY && c.states[y * layer + z * c.sizeX + x] != null; y++) {
                    outdoors &= air(c.states[y * layer + z * c.sizeX + x]);
                }
                if (!outdoors || c.states[i] == null || Math.hypot(plan.frame.p(x + c.x0, z + c.z0), plan.frame.q(x + c.x0, z + c.z0)) > plan.radius - 6) {
                    continue;
                }
                open++;
                if (level[i] < 7) {
                    dim++;
                }
            }
        }
        assertTrue(open > 1000, dome + ": only " + open + " open street cells");
        assertTrue(dim <= open / 50, dome + ": " + dim + " of " + open + " open street cells are under light 7");
    }

    /** The depot and the workshop read as places people worked in: furnished from the pack's furniture mods, not bare. */
    @ParameterizedTest
    @MethodSource("domes")
    void theDepotAndTheWorkshopAreFurnished(String dome) {
        DomeCity.Plan plan = DomeCity.plan(site(dome));
        DomeCity.Canvas canvas = drawn(plan);
        for (String role : List.of("depot", "workshop")) {
            Building b = plan.buildings.stream().filter(x -> role.equals(x.role)).findFirst().orElseThrow();
            int furniture = 0;
            java.util.Set<String> kinds = new java.util.HashSet<>();
            for (int p = b.rect.p0() + 1; p < b.rect.p1(); p++) {
                for (int q = b.rect.q0() + 1; q < b.rect.q1(); q++) {
                    for (int y = plan.street + 1; y <= plan.street + 2; y++) {
                        String state = canvas.get(plan.frame.x(p, q), y, plan.frame.z(p, q));
                        if (state != null && !state.startsWith("minecraft:")) {
                            furniture++;
                            kinds.add(state.split("\\[")[0]);
                        }
                    }
                }
            }
            assertTrue(furniture >= 8 && kinds.size() >= 5, dome + ": the " + role + " has " + furniture + " pieces of " + kinds);
        }
    }
}
