package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

import dev.nc1107.packpack.DomeCityBuildings.Building;
import dev.nc1107.packpack.DomeCityBuildings.Kind;
import dev.nc1107.packpack.DomeCityBuildings.Opening;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.stream.Stream;
import org.junit.jupiter.api.DynamicContainer;
import org.junit.jupiter.api.DynamicTest;
import org.junit.jupiter.api.TestFactory;

/**
 * Walks the drawn city the way a player does, in through the airlock: from the pier's landing inside the door, down
 * its steps and through the vestibule, then on foot over anything solid, up a block at a time (stairs, slabs, a jump),
 * down a few, up and down ladders, through doors, swimming where there is water. Every door, every storey, the
 * bridges, the tower and the terraces have to be reached that way, and the city keeps out of the pier. Also: no water
 * is left free to run, and nowhere a player can stand is dark enough for monsters.
 */
class DomeCityWalkTest {

    private static final Map<String, DomeCity.Site> SITES = DomeCitySites.many();
    private static final int[][] SIDES = {{1, 0}, {-1, 0}, {0, 1}, {0, -1}};
    private static final int MAX_DROP = 4;

    /**
     * The checks run dome by dome on one walk of it: walking a whole dome is the slow part, and holding every dome's
     * walk at once runs the test JVM out of heap.
     */
    @TestFactory
    Stream<DynamicContainer> walkEveryDome() {
        return SITES.keySet().stream().sorted().map(dome -> {
            Walk[] walk = new Walk[1];
            java.util.function.Supplier<Walk> w = () -> walk[0] == null ? walk[0] = walk(dome) : walk[0];
            return DynamicContainer.dynamicContainer(dome, Stream.of(
                    DynamicTest.dynamicTest("the way in from the pier is clear", () -> theWayInFromThePierIsClear(dome, w.get())),
                    DynamicTest.dynamicTest("every door and every storey is reached on foot", () -> everyDoorAndEveryStoreyIsReachedOnFoot(dome, w.get())),
                    DynamicTest.dynamicTest("the bridges, the roof and the tower top are reached", () -> theBridgesTheRoofAndTheTowerTopAreReached(dome, w.get())),
                    DynamicTest.dynamicTest("the terraces are climbed", () -> theTerracesAreClimbed(dome, w.get())),
                    DynamicTest.dynamicTest("the water is held in", () -> theWaterIsHeldIn(dome, w.get())),
                    DynamicTest.dynamicTest("nowhere a player walks is dark enough for monsters", () -> {
                        try {
                            nowhereAPlayerWalksIsDarkEnoughForMonsters(dome, w.get());
                        } finally {
                            walk[0] = null;
                        }
                    })));
        });
    }

    private static String id(String state) {
        return state.split("\\[")[0];
    }

    static boolean water(String state) {
        if (state == null) {
            return false;
        }
        String id = id(state);
        return id.equals("minecraft:water") || id.equals("minecraft:kelp") || id.equals("minecraft:kelp_plant")
                || id.equals("minecraft:seagrass") || state.contains("waterlogged=true");
    }

    /** What a player walks through: air, light, doors, ladders, plants, carpets, plates, signs, cobwebs and water. */
    static boolean open(String state) {
        if (state == null) {
            return false;
        }
        if (state.equals("minecraft:air") || state.startsWith("minecraft:light[") || water(state)) {
            return true;
        }
        String id = id(state);
        return id.endsWith("_door") || id.equals("minecraft:ladder") || id.endsWith("_carpet") || id.endsWith("doormat") || id.endsWith("pressure_plate")
                || id.endsWith("_sign") || id.endsWith("_banner") || id.endsWith("torch") || id.equals("minecraft:cobweb")
                || id.equals("minecraft:lily_pad") || id.equals("minecraft:vine") || id.equals("minecraft:glow_lichen")
                || id.matches("minecraft:(short_grass|tall_grass|fern|dandelion|poppy|cornflower|allium|blue_orchid|azure_bluet|oxeye_daisy)")
                || id.matches("minecraft:(wheat|carrots|potatoes|beetroots)") || id.equals("farmersdelight:cabbages");
    }

    /** Blocks a player cannot step up onto: a fence, a wall or a railing is a block and a half high. */
    static boolean tall(String state) {
        String id = id(state);
        return id.contains("fence") || id.endsWith("_wall") || id.equals("minecraft:iron_bars") || id.endsWith("_pane");
    }

    static boolean ladder(String state) {
        return state != null && id(state).equals("minecraft:ladder");
    }

    private static final int OPEN = 1;
    private static final int TALL = 2;
    private static final int LADDER = 4;
    private static final int WATER = 8;
    private static final int SOLID = 16;

    /** What the walk needs to know of every cell of a canvas, worked out once per distinct block state. */
    private static int[] classify(DomeCity.Canvas c) {
        Map<String, Integer> known = new java.util.HashMap<>();
        int[] kinds = new int[c.states.length];
        for (int i = 0; i < kinds.length; i++) {
            String state = c.states[i];
            if (state != null) {
                kinds[i] = known.computeIfAbsent(state, st -> (open(st) ? OPEN : SOLID) | (tall(st) ? TALL : 0) | (ladder(st) ? LADDER : 0)
                        | (water(st) ? WATER : 0));
            }
        }
        return kinds;
    }

    /** {@code inTheWay} is what the city drew where the pier stands, before the pier was laid over it. */
    private record Walk(DomeCity.Plan plan, DomeCity.Canvas c, int[] kinds, boolean[] reached, List<String> inTheWay) {
        int index(int x, int y, int z) {
            return ((y - c.y0) * c.sizeZ + (z - c.z0)) * c.sizeX + (x - c.x0);
        }

        int kind(int x, int y, int z) {
            return c.contains(x, y, z) ? kinds[index(x, y, z)] : 0;
        }

        boolean at(int p, int y, int q) {
            int x = plan.frame.x(p, q);
            int z = plan.frame.z(p, q);
            return c.contains(x, y, z) && reached[index(x, y, z)];
        }

        /** Whether a player can be with their feet in a cell: room for the body, and something under it or a ladder or water to hold on to. */
        boolean stand(int x, int y, int z) {
            int feet = kind(x, y, z);
            if ((feet & OPEN) == 0 || (kind(x, y + 1, z) & OPEN) == 0) {
                return false;
            }
            int below = kind(x, y - 1, z);
            return (feet & (LADDER | WATER)) != 0 || (below & SOLID) != 0 && (below & TALL) == 0 || (below & WATER) != 0;
        }
    }

    private static String get(DomeCity.Canvas c, int x, int y, int z) {
        return c.contains(x, y, z) ? c.states[((y - c.y0) * c.sizeZ + (z - c.z0)) * c.sizeX + (x - c.x0)] : null;
    }

    private static Walk walk(String dome) {
        DomeCity.Plan plan = DomeCity.plan(SITES.get(dome));
        DomeCity.Canvas c = AirlockPier.canvas(plan.site);
        plan.draw(c);
        List<String> inTheWay = AirlockPier.overlaps(plan, c);
        AirlockPier.lay(plan, c);
        boolean[] reached = new boolean[c.states.length];
        Walk w = new Walk(plan, c, classify(c), reached, inTheWay);
        ArrayDeque<int[]> queue = new ArrayDeque<>();
        int[] landing = AirlockPier.landing(plan);
        assertTrue(w.stand(landing[0], landing[1], landing[2]), dome + ": no room to stand on the pier's landing at " + java.util.Arrays.toString(landing));
        reached[w.index(landing[0], landing[1], landing[2])] = true;
        queue.add(landing);
        List<int[]> next = new ArrayList<>();
        while (!queue.isEmpty()) {
            int[] n = queue.poll();
            int x = n[0];
            int y = n[1];
            int z = n[2];
            next.clear();
            if ((w.kind(x, y, z) & (LADDER | WATER)) != 0) {
                next.add(new int[]{x, y + 1, z});
            }
            next.add(new int[]{x, y - 1, z});
            boolean headroom = (w.kind(x, y + 2, z) & OPEN) != 0;
            for (int[] side : SIDES) {
                int tx = x + side[0];
                int tz = z + side[1];
                next.add(new int[]{tx, y, tz});
                if (headroom) {
                    next.add(new int[]{tx, y + 1, tz});
                }
                if ((w.kind(tx, y, tz) & OPEN) != 0 && (w.kind(tx, y + 1, tz) & OPEN) != 0) {
                    for (int drop = 1; drop <= MAX_DROP && (w.kind(tx, y - drop + 1, tz) & OPEN) != 0; drop++) {
                        if (w.stand(tx, y - drop, tz)) {
                            next.add(new int[]{tx, y - drop, tz});
                            break;
                        }
                    }
                }
            }
            for (int[] t : next) {
                if (!c.contains(t[0], t[1], t[2]) || !w.stand(t[0], t[1], t[2])) {
                    continue;
                }
                int i = w.index(t[0], t[1], t[2]);
                if (!reached[i]) {
                    reached[i] = true;
                    queue.add(t);
                }
            }
        }
        return w;
    }

    /**
     * The city draws nothing where the pier stands, every step of the pier is walked down from the landing, and the
     * street in front of the vestibule is open the pier's width, two blocks high, with Council Way's forecourt on it.
     */
    private static void theWayInFromThePierIsClear(String dome, Walk w) {
        DomeCity.Plan plan = w.plan();
        assertTrue(w.inTheWay().isEmpty(), dome + ": the city builds in the pier, e.g. " + w.inTheWay().stream().limit(5).toList());
        List<String> missed = new ArrayList<>();
        AirlockPier.Blueprint pier = AirlockPier.blueprint();
        int vestibule = -pier.cells().stream().mapToInt(AirlockPier.Cell::along).min().orElseThrow();
        assertEquals(vestibule + 1, DomeCity.AIRLOCK_DEPTH, "the city leaves the vestibule and the mouth to the pier");
        for (int along = -DomeCity.AIRLOCK_DEPTH + 1; along <= pier.rise() + 1; along++) {
            int floor = Math.max(0, Math.min(along, pier.rise()));
            int[] cell = AirlockPier.at(plan, along, 0, floor + 1);
            if (!w.reached()[w.index(cell[0], cell[1], cell[2])]) {
                missed.add("pier " + along);
            }
        }
        for (int q = plan.doorQ - 1; q <= plan.doorQ + 1; q++) {
            for (int up = 1; up <= 2; up++) {
                int x = plan.frame.x(plan.mouthP(), q);
                int z = plan.frame.z(plan.mouthP(), q);
                if ((w.kind(x, plan.street + up, z) & OPEN) == 0) {
                    missed.add("in front of the vestibule " + q + " +" + up + " is " + get(w.c(), x, plan.street + up, z));
                }
            }
        }
        if (!w.at(plan.mouthP(), plan.street + 1, plan.doorQ)) {
            missed.add("the street in front of the vestibule");
        }
        if (!"forecourt".equals(plan.groundAt(plan.mouthP() - 1, plan.doorQ))) {
            missed.add("the forecourt in front of the vestibule is " + plan.groundAt(plan.mouthP() - 1, plan.doorQ));
        }
        assertTrue(missed.isEmpty(), dome + ": " + missed);
    }

    /** Every building is walked into through its doors, and every storey of it is reached up its ladder. */
    private static void everyDoorAndEveryStoreyIsReachedOnFoot(String dome, Walk w) {
        DomeCity.Plan plan = w.plan();
        int s = plan.street;
        List<String> missed = new ArrayList<>();
        for (Building b : plan.buildings) {
            if (b.kind == Kind.YARD) {
                continue;
            }
            int[] d = b.door();
            if (!w.at(d[0] + b.front.dp, s + 1, d[1] + b.front.dq) || !w.at(d[0] - b.front.dp, s + 1, d[1] - b.front.dq)) {
                missed.add(b.kind + " " + b.rect + " front door");
            }
            for (Opening o : b.openings) {
                int fy = s + o.storey() * DomeCity.STOREY + 1;
                if (!w.at(o.p() + o.out().dp, fy, o.q() + o.out().dq) || !w.at(o.p() - o.out().dp, fy, o.q() - o.out().dq)) {
                    missed.add(b.kind + " " + b.rect + " walkway door at " + o);
                }
            }
            if (b.kind == Kind.GREENHOUSE) {
                continue;
            }
            for (int storey = 0; storey < b.floors; storey++) {
                boolean any = false;
                for (int p = b.rect.p0() + 1; p < b.rect.p1() && !any; p++) {
                    for (int q = b.rect.q0() + 1; q < b.rect.q1() && !any; q++) {
                        any = w.at(p, s + storey * DomeCity.STOREY + 1, q);
                    }
                }
                if (!any) {
                    missed.add(b.kind + " " + b.rect + " storey " + storey);
                }
            }
        }
        assertTrue(missed.isEmpty(), dome + ": " + missed.size() + " not reached, e.g. " + missed.stream().limit(6).toList());
    }

    /** The upper walk: every bridge deck end to end, the hall's roof and the tower's lantern room. */
    private static void theBridgesTheRoofAndTheTowerTopAreReached(String dome, Walk w) {
        DomeCity.Plan plan = w.plan();
        assertTrue(plan.bridges.size() >= 4, dome + ": only " + plan.bridges.size() + " bridges");
        List<String> missed = new ArrayList<>();
        for (DomeCityBridges.Bridge bridge : plan.bridges) {
            for (int p = bridge.deck.p0(); p <= bridge.deck.p1(); p++) {
                for (int q = bridge.deck.q0(); q <= bridge.deck.q1(); q++) {
                    if (!w.at(p, bridge.y + 1, q)) {
                        missed.add("deck " + p + "," + q);
                    }
                }
            }
        }
        int roof = plan.street + DomeCityCivic.Hall.WALL_TOP + 1;
        if (!w.at(DomeCityCivic.Hall.HALF - 2, roof, 0)) {
            missed.add("hall roof");
        }
        DomeCityTower tower = plan.pieces.stream().filter(DomeCityTower.class::isInstance).map(DomeCityTower.class::cast).findFirst().orElseThrow();
        if (!w.at(2, tower.lanternFloor + 1, 2)) {
            missed.add("tower lantern room");
        }
        assertTrue(missed.isEmpty(), dome + ": " + missed.size() + " not reached, e.g. " + missed.stream().limit(6).toList());
    }

    /** Every tier of the terraces is walked onto, up the stairs. */
    private static void theTerracesAreClimbed(String dome, Walk w) {
        DomeCity.Plan plan = w.plan();
        int tops = 0;
        int reached = 0;
        int[] tiers = new int[DomeCityTerraces.TIERS + 1];
        int r = (int) plan.radius;
        for (int p = -r; p <= r; p++) {
            for (int q = -r; q <= r; q++) {
                DomeCityTerraces.Top top = DomeCityTerraces.top(plan, p, q);
                int y = plan.street + top.height() + 1;
                int x = plan.frame.x(p, q);
                int z = plan.frame.z(p, q);
                if (top.height() == 0 || top.stair() != null || !w.stand(x, y, z)) {
                    continue;
                }
                tops++;
                if (w.at(p, y, q)) {
                    reached++;
                    tiers[top.height() / DomeCityTerraces.RISE]++;
                }
            }
        }
        for (int tier = 1; tier <= DomeCityTerraces.TIERS; tier++) {
            assertTrue(tiers[tier] > 50, dome + ": tier " + tier + " walked on at " + tiers[tier] + " cells");
        }
        assertTrue(reached >= tops * 0.9, dome + ": " + reached + " of " + tops + " terrace cells reached");
    }

    /** Every water block is held on all four sides and underneath by water or a solid block, so nothing runs. */
    private static void theWaterIsHeldIn(String dome, Walk w) {
        DomeCity.Canvas c = w.c();
        List<String> leaks = new ArrayList<>();
        int water = 0;
        for (int y = c.y0; y < c.y0 + c.sizeY; y++) {
            for (int z = c.z0; z < c.z0 + c.sizeZ; z++) {
                for (int x = c.x0; x < c.x0 + c.sizeX; x++) {
                    if (!water(get(c, x, y, z))) {
                        continue;
                    }
                    water++;
                    int[][] around = {{1, 0, 0}, {-1, 0, 0}, {0, 0, 1}, {0, 0, -1}, {0, -1, 0}};
                    for (int[] a : around) {
                        String next = get(c, x + a[0], y + a[1], z + a[2]);
                        if (!water(next) && (next == null || open(next) || tall(next) || id(next).endsWith("_slab") || id(next).endsWith("_stairs"))) {
                            leaks.add(x + " " + y + " " + z + " runs into " + next);
                        }
                    }
                }
            }
        }
        assertTrue(water > 200, dome + ": only " + water + " water blocks");
        assertTrue(leaks.isEmpty(), dome + ": " + leaks.size() + " leaks, e.g. " + leaks.stream().limit(5).toList());
    }

    /** The light a block gives, as far as the test knows it: the invisible lights, the vanilla lamps and the mods' lanterns. */
    static int emits(String state) {
        if (state == null) {
            return 0;
        }
        if (state.startsWith("minecraft:light[level=")) {
            return Integer.parseInt(state.substring("minecraft:light[level=".length(), state.indexOf(']')));
        }
        String id = id(state);
        if (id.matches("minecraft:(lantern|sea_lantern|glowstone|shroomlight|jack_o_lantern|beacon)")) {
            return 15;
        }
        if (id.matches("minecraft:(torch|wall_torch|end_rod)") || id.startsWith("mcwlights:") && !state.contains("lit=false")) {
            return 14;
        }
        if (id.equals("minecraft:sea_pickle") && state.contains("waterlogged=true")) {
            return 12;
        }
        return 0;
    }

    /** Whether light passes a block: whatever a player walks through, and glass, leaves, railings and the like. */
    static boolean clear(String state) {
        if (state == null) {
            return false;
        }
        String id = id(state);
        return open(state) || tall(state) || id.contains("glass") || id.endsWith("_leaves") || id.contains("lantern") || id.equals("minecraft:chain");
    }

    /** A floor a monster could spawn on: a whole block, not a slab, stair, glass or farmland. */
    static boolean spawnFloor(String state) {
        if (state == null || open(state) || tall(state)) {
            return false;
        }
        String id = id(state);
        return id.startsWith("minecraft:") && !id.endsWith("_slab") && !id.endsWith("_stairs") && !id.contains("glass") && !id.endsWith("_leaves")
                && !id.equals("minecraft:farmland") && !id.contains("lantern") && emits(state) == 0 && !id.equals("minecraft:chest")
                && !id.equals("minecraft:barrel") && !id.equals("minecraft:composter") && !id.equals("minecraft:lectern");
    }

    /**
     * Monsters spawn where the block light is 0. Wherever a player can walk to and stand on a whole block, the city's
     * lights reach, counted the way light spreads (one level less a block) from the lights the test knows of alone.
     */
    private static void nowhereAPlayerWalksIsDarkEnoughForMonsters(String dome, Walk w) {
        DomeCity.Canvas c = w.c();
        int layer = c.sizeX * c.sizeZ;
        int[] light = new int[c.states.length];
        ArrayDeque<Integer> queue = new ArrayDeque<>();
        for (int i = 0; i < c.states.length; i++) {
            light[i] = emits(c.states[i]);
            if (light[i] > 0) {
                queue.add(i);
            }
        }
        int[] steps = {1, -1, c.sizeX, -c.sizeX, layer, -layer};
        while (!queue.isEmpty()) {
            int i = queue.poll();
            for (int step : steps) {
                int j = i + step;
                boolean wraps = step == 1 && j % c.sizeX == 0 || step == -1 && i % c.sizeX == 0;
                if (j < 0 || j >= light.length || wraps || !clear(c.states[j]) || light[j] >= light[i] - 1) {
                    continue;
                }
                light[j] = light[i] - 1;
                queue.add(j);
            }
        }
        List<String> dark = new ArrayList<>();
        for (int i = layer; i < c.states.length; i++) {
            if (w.reached()[i] && light[i] == 0 && spawnFloor(c.states[i - layer])) {
                int x = i % c.sizeX + c.x0;
                int z = (i / c.sizeX) % c.sizeZ + c.z0;
                int y = i / layer + c.y0;
                dark.add(x + " " + y + " " + z + " on " + c.states[i - layer]);
            }
        }
        assertTrue(dark.isEmpty(), dome + ": " + dark.size() + " dark places a player reaches, e.g. " + dark.stream().limit(8).toList());
    }
}
