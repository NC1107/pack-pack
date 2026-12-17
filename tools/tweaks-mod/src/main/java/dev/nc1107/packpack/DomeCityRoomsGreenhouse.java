package dev.nc1107.packpack;

import dev.nc1107.packpack.DomeCity.Dir;
import dev.nc1107.packpack.DomeCity.Extra;
import dev.nc1107.packpack.DomeCity.Painter;
import dev.nc1107.packpack.DomeCity.Rect;
import dev.nc1107.packpack.DomeCityBuildings.Building;
import java.util.List;
import java.util.SplittableRandom;

/**
 * The greenhouse as someone who loved it left it: a potting bench along the back wall under a shelf and a hanging
 * lamp, a reading corner on a rug with a tea tray and a lamp, rain barrels at the ends of the paths, a trellis and
 * hanging planters, with the crop rows and the water channel left as they were. "d" counts cells from the back wall
 * towards the door and "l" counts cells sideways from the door line.
 */
final class DomeCityRoomsGreenhouse {

    private static final List<String> BENCH_TOPS = List.of(
            "cluttered:watering_can[facing={F}]",
            "cluttered:two_flower_pots[facing={F}]",
            "cluttered:mini_cactus_set[facing={F}]",
            "dustydecorations:jars[amount=3,facing={F}]",
            "cluttered:small_glass_jars[facing={F}]",
            "handcrafted:wood_bowl[facing={F},pieces=3]",
            "minecraft:potted_fern",
            "cluttered:watering_can_copper[facing={F}]",
            "cluttered:rover_mug[facing={F}]",
            "dustydecorations:books[facing={F},texture=1]",
            "dustydecorations:ceramic_pot[amount=2,facing={F}]");

    private static final List<String> POTS = List.of("minecraft:potted_fern", "minecraft:potted_azalea_bush", "minecraft:potted_dandelion",
            "minecraft:potted_cornflower");

    private final Building b;
    private final Painter g;
    private final SplittableRandom random;
    private final Dir into;
    private final Dir back;
    private final Dir side;
    private final int street;
    private final int depth;
    private final int[] door;
    private int lo;
    private int hi;

    private DomeCityRoomsGreenhouse(Building b, Painter g, SplittableRandom random) {
        this.b = b;
        this.g = g;
        this.random = random;
        into = b.front;
        back = into.opposite();
        side = into.clockwise();
        street = b.plan.street;
        door = b.door();
        Rect r = b.rect;
        depth = (into == Dir.OUT || into == Dir.IN ? r.width() : r.depth()) - 2;
        lo = 0;
        hi = 0;
        for (int l = -20; l <= 20; l++) {
            if (inside(p(0, l), q(0, l))) {
                lo = Math.min(lo, l);
                hi = Math.max(hi, l);
            }
        }
    }

    static void dress(Building b, Painter g, SplittableRandom random) {
        new DomeCityRoomsGreenhouse(b, g, random).dress();
    }

    private int p(int d, int l) {
        return door[0] - into.dp * (depth - d) + side.dp * l;
    }

    private int q(int d, int l) {
        return door[1] - into.dq * (depth - d) + side.dq * l;
    }

    private boolean inside(int p, int q) {
        Rect r = b.rect;
        return p > r.p0() && p < r.p1() && q > r.q0() && q < r.q1() && g.columnOnCanvas(p, q);
    }

    private boolean valid(int d, int l) {
        return d >= 0 && d < depth && inside(p(d, l), q(d, l));
    }

    private String at(int d, int l, int y) {
        return g.get(p(d, l), y, q(d, l));
    }

    private void put(int d, int l, int y, String state) {
        g.put(p(d, l), y, q(d, l), state);
    }

    /** The invisible room lights sit at street + 3 on a grid; furniture keeps off those cells. */
    private boolean lightCell(int d, int l, int y) {
        int p = p(d, l);
        int q = q(d, l);
        return y == street + 3 && (p - b.rect.p0() - 2) % 4 == 0 && (q - b.rect.q0() - 2) % 4 == 0 && p > b.rect.p0() + 1 && q > b.rect.q0() + 1;
    }

    private boolean free(int d, int l) {
        return valid(d, l) && at(d, l, street + 2) != null && "minecraft:air".equals(at(d, l, street + 2));
    }

    /** A floor of planks where the beds were, so furniture stands on something that is not farmland. */
    private void deck(int d, int l) {
        if ("minecraft:water".equals(at(d, l, street))) {
            return;
        }
        put(d, l, street, "minecraft:spruce_planks");
        put(d, l, street + 1, "minecraft:air");
        put(d, l, street + 2, "minecraft:air");
    }

    private boolean decked(int d, int l) {
        return valid(d, l) && "minecraft:spruce_planks".equals(at(d, l, street)) && "minecraft:air".equals(at(d, l, street + 1));
    }

    private String state(String template, Dir facing) {
        return template.replace("{F}", g.face(facing));
    }

    private void dress() {
        int sign = random.nextBoolean() ? 1 : -1;
        bench(-sign);
        nook(sign);
        wallSign();
        doorCorners();
        sideShelves();
        barrels();
        trellis();
        hangingPlanters();
        toolHooks();
        overgrowth();
    }

    /** The potting bench: counters along the back wall with the day's work on them, a stool, a shelf above. */
    private void bench(int sign) {
        int far = sign > 0 ? hi : lo;
        int built = 0;
        for (int l = sign * 2; sign > 0 ? l <= far : l >= far; l += sign) {
            if (!valid(0, l)) {
                continue;
            }
            deck(0, l);
            put(0, l, street + 1, state("handcrafted:spruce_counter[facing={F},counter=spruce_planks,type=1]", into));
            String top = built == 1 || l == far && built == 0 ? "mcwlights:tavern_lantern[hanging=false]" : BENCH_TOPS.get(random.nextInt(BENCH_TOPS.size()));
            put(0, l, street + 2, state(top, into));
            if (!lightCell(0, l, street + 3)) {
                put(0, l, street + 3, state(built % 2 == 0 ? "handcrafted:spruce_shelf[facing={F},shape=single,type=2]"
                        : "cluttered:hanging_shelves_plants[facing={F}]", into));
            }
            if (valid(1, l)) {
                deck(1, l);
            }
            built++;
        }
        int stool = sign * 3;
        if (built > 1 && decked(1, stool)) {
            put(1, stool, street + 1, state("handcrafted:spruce_chair[facing={F},color=none]", back));
        }
        if (built > 0 && decked(1, sign * 2)) {
            put(1, sign * 2, street + 1, "supplementaries:sack[open=false]");
        }
    }

    /** The reading corner: a standing lamp, an armchair against the wall, a side table with the tea tray, on a rug. */
    private void nook(int sign) {
        int far = sign > 0 ? hi : lo;
        if (Math.abs(far) < 2) {
            return;
        }
        for (int l = sign * 2; Math.abs(l) <= Math.abs(far); l += sign) {
            for (int d = 0; d <= 1; d++) {
                if (valid(d, l)) {
                    deck(d, l);
                }
            }
        }
        String facing = g.face(into);
        put(0, sign * 2, street + 1, "cluttered:cottage_standing_lamp[facing=" + facing + ",part=1]");
        put(0, sign * 2, street + 2, "cluttered:cottage_standing_lamp[facing=" + facing + ",part=2]");
        if (Math.abs(far) >= 3) {
            put(0, sign * 3, street + 1, state("handcrafted:spruce_chair[facing={F},color=none]", into));
            put(0, sign * 3, street + 3, state("cluttered:mini_hanging_terrariums[facing={F}]", into));
        }
        if (Math.abs(far) >= 4) {
            put(0, sign * 4, street + 1, state("cluttered:cottage_side_table[facing={F}]", into));
            put(0, sign * 4, street + 2, state("cluttered:flower_tea_kettle[facing={F}]", into));
        }
        if (Math.abs(far) >= 5 && free(0, sign * 5)) {
            deck(0, sign * 5);
            put(0, sign * 5, street + 1, state("cluttered:plant_ladder[facing={F}]", into));
        }
        for (int l = sign * 2; Math.abs(l) <= Math.min(Math.abs(far), 4); l += sign) {
            if (decked(1, l)) {
                put(1, l, street + 1, l == sign * 3 ? "minecraft:light_gray_carpet" : "minecraft:white_carpet");
            }
        }
        int lampL = sign * Math.min(3, Math.abs(far));
        if (valid(0, lampL)) {
            put(0, lampL, street + 4, "mcwlights:chain_lantern[hanging=true]");
        }
    }

    /** Beside the door: a rain barrel and a basket of the day's picking, with tools on a rope. */
    private void doorCorners() {
        for (int l : new int[]{lo, hi}) {
            int d = depth - 1;
            if (Math.abs(l) < 2 || !valid(d, l) || !"minecraft:air".equals(at(d, l, street + 2))) {
                continue;
            }
            deck(d, l);
            if (l == lo) {
                put(d, l, street + 1, "minecraft:barrel[facing=up,open=false]");
                put(d, l, street + 2, state("cluttered:watering_can[facing={F}]", back));
            } else {
                put(d, l, street + 1, "minecraft:water_cauldron[level=3]");
            }
            int next = l - Integer.signum(l);
            if (d > 0 && valid(d - 1, l) && decked(d - 1, l)) {
                put(d - 1, l, street + 1, state("dustydecorations:wicker_basket[facing={F}]", side));
            }
            if (Math.abs(next) >= 2 && valid(d, next)) {
                deck(d, next);
                put(d, next, street + 1, state("dustydecorations:coiled_rope[facing={F}]", back));
            }
        }
    }

    /** Shelves of seedlings screwed to the side walls. */
    private void sideShelves() {
        for (int l : new int[]{lo, hi}) {
            Dir toWall = l > 0 ? side : side.opposite();
            for (int d = 1; d < depth - 1; d += 2) {
                if (valid(d, l) && "minecraft:air".equals(at(d, l, street + 3)) && !lightCell(d, l, street + 3)) {
                    put(d, l, street + 3, state(d % 4 == 1 ? "cluttered:hanging_shelves_plants[facing={F}]" : "handcrafted:spruce_shelf[facing={F},shape=single,type=3]",
                            toWall.opposite()));
                    break;
                }
            }
        }
    }

    /** The garden society's board over the door line, with the one thing someone always had to be reminded of. */
    private void wallSign() {
        if (!valid(0, 0)) {
            return;
        }
        int y = lightCell(0, 0, street + 3) ? street + 4 : street + 3;
        put(0, 0, y, "minecraft:spruce_wall_sign[facing=" + g.face(into) + "]");
        g.extra(p(0, 0), y, q(0, 0), Extra.sign("KELP LANDING", "garden society", "water at dawn", "cabbages are Ines's"));
    }

    /** Rain barrels, a watering cauldron and a pile of sacks where the dirt paths end against the side walls. */
    private void barrels() {
        int placed = 0;
        for (int l : new int[]{lo, hi}) {
            for (int d = 0; d < depth; d++) {
                if (!valid(d, l) || !"minecraft:coarse_dirt".equals(at(d, l, street)) || Math.abs(l) < 2
                        || !"minecraft:air".equals(at(d, l, street + 1))) {
                    continue;
                }
                switch (placed % 3) {
                    case 0 -> {
                        put(d, l, street + 1, "minecraft:barrel[facing=up,open=false]");
                        put(d, l, street + 2, state("cluttered:watering_can_copper[facing={F}]", l > 0 ? side.opposite() : side));
                    }
                    case 1 -> put(d, l, street + 1, "minecraft:water_cauldron[level=3]");
                    default -> {
                        put(d, l, street + 1, "supplementaries:sack[open=false]");
                        if (valid(d, l - Integer.signum(l))) {
                            put(d, l - Integer.signum(l), street + 1, state("dustydecorations:coiled_rope[facing={F}]", side));
                        }
                    }
                }
                placed++;
            }
        }
    }

    /** Open spruce trapdoors on the posts of the side walls for something to climb, with a vine already started. */
    private void trellis() {
        int made = 0;
        for (int l : new int[]{lo, hi}) {
            Dir toWall = l > 0 ? side : side.opposite();
            for (int d = 1; d < depth - 1 && made < 2; d++) {
                int wp = p(d, l) + toWall.dp;
                int wq = q(d, l) + toWall.dq;
                String post = g.get(wp, street + 3, wq);
                if (post == null || !post.contains("stripped_birch_log") || !"minecraft:air".equals(at(d, l, street + 3))) {
                    continue;
                }
                for (int y = street + 2; y <= street + 4; y++) {
                    if ("minecraft:air".equals(at(d, l, y))) {
                        put(d, l, y, "minecraft:spruce_trapdoor[facing=" + g.face(toWall.opposite()) + ",half=bottom,open=true]");
                    }
                }
                made++;
                d += 2;
            }
        }
    }

    /** Pots on chains from the roof beams, over the beds where nothing else is in the way. */
    private void hangingPlanters() {
        int hung = 0;
        for (int d = depth - 1; d >= 0 && hung < 4; d--) {
            for (int l : new int[]{-1, 1, -2, 2}) {
                if (!valid(d, l) || lightCell(d, l, street + 3) || !"minecraft:air".equals(at(d, l, street + 3))
                        || !"minecraft:air".equals(at(d, l, street + 4)) || random.nextInt(3) > 0) {
                    continue;
                }
                put(d, l, street + 4, "minecraft:chain[axis=y]");
                put(d, l, street + 3, POTS.get(random.nextInt(POTS.size())));
                hung++;
                break;
            }
        }
    }

    /** Tools on hooks beside the door, on the wall's posts, where the door wall has one. */
    private void toolHooks() {
        for (int l : new int[]{-3, -2, 2, 3}) {
            int d = depth - 1;
            if (!valid(d, l) || !"minecraft:air".equals(at(d, l, street + 2))) {
                continue;
            }
            String post = g.get(p(d, l) + into.dp, street + 2, q(d, l) + into.dq);
            if (post != null && post.contains("stripped_birch_log")) {
                put(d, l, street + 2, "minecraft:tripwire_hook[facing=" + g.face(back) + ",attached=false,powered=false]");
            }
        }
    }

    /** Lily pads on the channel, moss and ferns along the dirt paths: nobody has weeded it for decades. */
    private void overgrowth() {
        for (int d = 0; d < depth; d++) {
            for (int l = lo; l <= hi; l++) {
                if (!valid(d, l) || !"minecraft:air".equals(at(d, l, street + 1))) {
                    continue;
                }
                String floor = at(d, l, street);
                int roll = random.nextInt(10);
                if ("minecraft:water".equals(floor) && roll < 3) {
                    put(d, l, street + 1, "minecraft:lily_pad");
                } else if ("minecraft:coarse_dirt".equals(floor) && roll < 2) {
                    put(d, l, street + 1, roll == 0 ? "minecraft:moss_carpet" : "minecraft:fern");
                }
            }
        }
    }
}
