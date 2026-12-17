package dev.nc1107.packpack;

import dev.nc1107.packpack.DomeCity.Dir;
import dev.nc1107.packpack.DomeCity.Painter;
import dev.nc1107.packpack.DomeCityBuildings.Building;
import java.util.HashSet;
import java.util.Set;
import java.util.SplittableRandom;

/**
 * The works yard as somebody's trade left it: a lean-to workbench at the back, a table with benches and a lantern, a
 * drying line, woodpile or garden bed down one side and a stock of barrels or gear at the back of the other. The middle
 * three cells stay clear from the door to the back so a player can still build there.
 *
 * <p>Cells are named by depth {@code d} (0 at the door edge, counting towards the back) and lateral {@code l} (0 on
 * the door's line, positive towards the way the frame turns clockwise).
 */
final class DomeCityRoomsYard {

    private static final int MIN_SIZE = 11;
    private static final int CLEAR_BAND = 1;

    private final Building b;
    private final Painter g;
    private final int street;
    private final int[] door;
    private final Dir back;
    private final Dir across;
    private final int depth;
    private final int lo;
    private final int hi;
    private final Set<Long> used = new HashSet<>();
    private final String toDoor;
    private final String towardBack;

    private DomeCityRoomsYard(Building b, Painter g) {
        this.b = b;
        this.g = g;
        street = b.plan.street;
        door = b.door();
        back = b.front.opposite();
        across = b.front.clockwise();
        boolean alongP = b.front == Dir.OUT || b.front == Dir.IN;
        depth = alongP ? b.rect.width() : b.rect.depth();
        int low = 0;
        int high = 0;
        for (int l = -depth; l <= depth; l++) {
            if (b.rect.contains(p(0, l), q(0, l))) {
                low = Math.min(low, l);
                high = Math.max(high, l);
            }
        }
        lo = low;
        hi = high;
        toDoor = g.face(b.front);
        towardBack = g.face(back);
    }

    static void furnish(Building b, Painter g, SplittableRandom random) {
        DomeCityRoomsYard yard = new DomeCityRoomsYard(b, g);
        if (yard.depth >= MIN_SIZE && yard.hi - yard.lo + 1 >= MIN_SIZE) {
            yard.lay(random);
        }
    }

    private int p(int d, int l) {
        return door[0] + back.dp * d + across.dp * l;
    }

    private int q(int d, int l) {
        return door[1] + back.dq * d + across.dq * l;
    }

    private void put(int d, int l, int dy, String state) {
        g.put(p(d, l), street + dy, q(d, l), state);
        used.add(d * 4096L + l);
    }

    private void ground(int d, int l, String state) {
        g.put(p(d, l), street, q(d, l), state);
    }

    private Dir lateral(int sign) {
        return sign > 0 ? across : across.opposite();
    }

    private String lateralFace(int sign) {
        return g.face(lateral(sign));
    }

    private void lay(SplittableRandom random) {
        int lmin = lo + 1;
        int lmax = hi - 1;
        int dmax = depth - 2;
        int a = random.nextBoolean() ? 1 : -1;
        int bSide = -a;
        int edgeA = a > 0 ? lmax : lmin;
        int edgeB = bSide > 0 ? lmax : lmin;
        int tradeA = random.nextInt(3);
        int tradeB = (tradeA + 1 + random.nextInt(2)) % 3;

        clearLeftovers(dmax);
        leanTo(dmax, edgeA, a);
        switch (tradeA) {
            case 0 -> dryingLine(2, dmax - 4, edgeA, a);
            case 1 -> woodpile(2, dmax - 4, edgeA, a, random);
            default -> gardenBed(2, dmax - 4, edgeA, a, random);
        }
        table(dmax / 2, edgeB - bSide, bSide);
        lampPost(1, edgeB, bSide);
        switch (tradeB) {
            case 0 -> fishingGear(dmax, edgeB, bSide);
            case 1 -> coopering(dmax, edgeB, bSide);
            default -> market(dmax, edgeB, bSide);
        }
        moss(random, dmax, lmin, lmax);
    }

    /** The two crates the plain yard left at the back corners make way for the fittings. */
    private void clearLeftovers(int dmax) {
        int span = (b.front == Dir.OUT || b.front == Dir.IN ? b.rect.depth() : b.rect.width()) / 2 - 1;
        for (int l : new int[]{span, -span}) {
            put(dmax, l, 1, "minecraft:air");
            put(dmax, l, 2, "minecraft:air");
        }
    }

    private void post(int d, int l, int height) {
        for (int y = 1; y <= height; y++) {
            put(d, l, y, "minecraft:dark_oak_log[axis=y]");
        }
    }

    /** A roofed workbench in the back corner: four posts, a slab roof, drawers and a crafting table, a lantern over a rug. */
    private void leanTo(int dmax, int edge, int side) {
        int near = edge - 2 * side;
        int mid = edge - side;
        int front = dmax - 2;
        for (int d : new int[]{front, dmax}) {
            post(d, edge, 3);
            post(d, near, 3);
        }
        for (int d = front; d <= dmax; d++) {
            for (int l : new int[]{edge, mid, near}) {
                put(d, l, 4, "minecraft:spruce_slab[type=top]");
            }
        }
        put(dmax, mid, 1, "another_furniture:spruce_drawer[facing=" + toDoor + ",open=false]");
        put(dmax, mid, 2, "dustydecorations:jars[amount=3,facing=" + toDoor + "]");
        put(dmax - 1, edge, 1, "dustydecorations:apple_barrel[facing=" + lateralFace(-side) + "]");
        put(dmax - 1, near, 1, "minecraft:crafting_table");
        put(dmax - 1, near, 2, "dustydecorations:scattered_papers[facing=" + toDoor + ",texture=2]");
        put(dmax - 1, mid, 1, "dustydecorations:burlap_carpet");
        put(front, mid, 1, "dustydecorations:burlap_carpet");
        put(dmax - 1, mid, 3, "minecraft:lantern[hanging=true]");
    }

    private void sign(int d, int l, String... lines) {
        put(d, l, 1, "minecraft:spruce_sign[rotation=" + DomeCityProps.rotation(g, b.front) + "]");
        g.extra(p(d, l), street + 1, q(d, l), DomeCity.Extra.sign(lines[0], lines[1], lines[2], lines[3]));
    }

    /** Net-mender's line: two posts, a rope between them, fish drying under it, a lantern on the front post. */
    private void dryingLine(int d0, int d1, int edge, int side) {
        post(d0, edge, 3);
        post(d1, edge, 3);
        String rope = "dustydecorations:rope[axis=" + g.axis(back) + "]";
        for (int d = d0 + 1; d < d1; d++) {
            put(d, edge, 3, rope);
            put(d, edge, 2, (d % 2 == 0 ? "dustydecorations:hanging_cod" : "dustydecorations:hanging_salmon")
                    + "[facing=" + lateralFace(side) + "]");
        }
        put(d0, edge - side, 2, "mcwlights:wall_lantern[facing=" + lateralFace(-side) + "]");
        put(d0 + 1, edge - side, 1, "dustydecorations:coiled_rope[facing=" + toDoor + "]");
        put(d1 - 1, edge - side, 1, "dustydecorations:wooden_buoys[facing=" + toDoor + ",texture=1]");
        sign(d1, edge - side, "NETS MENDED", "while you wait", "leave the fish", "on the line");
    }

    /** A stack of split logs with the chopping stump and the cleaver still in it, a lantern hung off a bracket post. */
    private void woodpile(int d0, int d1, int edge, int side, SplittableRandom random) {
        String log = "minecraft:" + (random.nextBoolean() ? "spruce" : "oak") + "_log[axis=" + g.axis(back) + "]";
        for (int d = d0; d < d1; d++) {
            for (int l : new int[]{edge, edge - side}) {
                put(d, l, 1, log);
                if (random.nextInt(10) < 7) {
                    put(d, l, 2, log);
                }
            }
        }
        put(d1, edge - side, 1, "minecraft:stripped_oak_log[axis=y]");
        put(d1, edge - side, 2, "dustydecorations:wedged_cleaver[face=floor,facing=" + lateralFace(-side) + "]");
        post(d1, edge, 3);
        put(d1 - 1, edge, 3, "minecraft:dark_oak_fence");
        put(d1 - 1, edge, 2, "minecraft:lantern[hanging=true]");
        sign(d0, edge - 2 * side, "FIREWOOD", "two coppers", "a bundle", "");
    }

    /** A sunk bed of grass and herbs with a composter and a basket at its end, somewhat gone to seed. */
    private void gardenBed(int d0, int d1, int edge, int side, SplittableRandom random) {
        String[] plants = {"minecraft:fern", "minecraft:sweet_berry_bush[age=3]", "minecraft:cornflower", "minecraft:azure_bluet",
                "minecraft:dead_bush", "minecraft:short_grass"};
        for (int d = d0; d < d1; d++) {
            for (int l : new int[]{edge, edge - side}) {
                ground(d, l, "minecraft:grass_block");
                put(d, l, 1, plants[random.nextInt(plants.length)]);
            }
        }
        put(d1, edge, 1, "minecraft:composter");
        put(d1, edge - side, 1, "dustydecorations:wicker_basket[facing=" + lateralFace(-side) + "]");
        put(d0, edge - 2 * side, 1, "dustydecorations:ceramic_pot[amount=2,facing=" + toDoor + "]");
        sign(d1 - 1, edge - 2 * side, "GREENS", "take what is", "ripe, leave a", "jar");
    }

    /** A table of two cells with a bench each side, a lantern, plates and a jar left out for supper. */
    private void table(int dt, int l, int side) {
        String table = "another_furniture:spruce_table[facing=north,leg_1=true,leg_2=true,leg_3=true,leg_4=true]";
        int other = l - side;
        put(dt, l, 1, table);
        put(dt, other, 1, table);
        put(dt, l, 2, "minecraft:lantern[hanging=false]");
        put(dt, other, 2, "handcrafted:white_crockery_combo");
        for (int bench : new int[]{l, other}) {
            put(dt - 1, bench, 1, bench(towardBack));
            put(dt + 1, bench, 1, bench(toDoor));
        }
        put(dt, l + side, 1, "dustydecorations:jars[amount=2,facing=" + lateralFace(-side) + "]");
    }

    private String bench(String facing) {
        return "handcrafted:dark_oak_bench[facing=" + facing + ",color=none,shape=single,waterlogged=false]";
    }

    /** A post with a bracket and a hanging lamp: light at head height over the yard's edge. */
    private void lampPost(int d, int edge, int side) {
        post(d, edge, 3);
        put(d, edge - side, 3, "minecraft:dark_oak_fence");
        put(d, edge - side, 2, "mcwlights:tavern_lantern[hanging=true]");
    }

    private void fishingGear(int dmax, int edge, int side) {
        put(dmax, edge, 1, "dustydecorations:rusted_anchor[facing=" + toDoor + "]");
        put(dmax, edge - side, 1, "dustydecorations:coiled_rope[facing=" + toDoor + "]");
        put(dmax - 1, edge, 1, "dustydecorations:wooden_buoys[facing=" + toDoor + ",texture=0]");
        put(dmax - 1, edge - side, 1, "dustydecorations:empty_barrel[facing=" + toDoor + "]");
        put(dmax - 1, edge - side, 2, "dustydecorations:glass_buoy[texture=2]");
        put(dmax, edge - 2 * side, 1, "dustydecorations:big_cooking_pot[facing=" + toDoor + "]");
        put(dmax - 1, edge - 2 * side, 1, "dustydecorations:fishing_lures[face=floor,facing=" + toDoor + ",texture=1]");
    }

    private void coopering(int dmax, int edge, int side) {
        put(dmax, edge, 1, "dustydecorations:empty_barrel[facing=" + toDoor + "]");
        put(dmax, edge, 2, "dustydecorations:empty_barrel[facing=" + toDoor + "]");
        put(dmax, edge - side, 1, "dustydecorations:potato_barrel[facing=" + toDoor + "]");
        put(dmax, edge - side, 2, "mcwlights:covered_lantern[hanging=false]");
        put(dmax - 1, edge, 1, "dustydecorations:apple_barrel[facing=" + toDoor + "]");
        put(dmax - 1, edge - side, 1, "dustydecorations:burlap_sack[amount=3,facing=" + toDoor + "]");
        put(dmax, edge - 2 * side, 1, "dustydecorations:burlap_sack[amount=2,facing=" + lateralFace(side) + "]");
    }

    private void market(int dmax, int edge, int side) {
        put(dmax, edge, 1, "dustydecorations:potato_barrel[facing=" + toDoor + "]");
        put(dmax, edge, 2, "minecraft:potted_fern");
        put(dmax, edge - side, 1, "dustydecorations:wicker_basket[facing=" + toDoor + "]");
        put(dmax - 1, edge, 1, "dustydecorations:ceramic_pot[amount=3,facing=" + toDoor + "]");
        put(dmax - 1, edge - side, 1, "dustydecorations:honey_jar[amount=2,facing=" + toDoor + "]");
        put(dmax, edge - 2 * side, 1, "dustydecorations:sea_pickle_barrel[facing=" + toDoor + "]");
        put(dmax, edge - 2 * side, 2, "minecraft:candle[candles=3,lit=true]");
    }

    /** Moss creeping over the paving at the yard's edges, never in the middle lane. */
    private void moss(SplittableRandom random, int dmax, int lmin, int lmax) {
        for (int d = 1; d <= dmax; d++) {
            for (int l = lmin; l <= lmax; l++) {
                if (Math.abs(l) > CLEAR_BAND && !used.contains(d * 4096L + l) && random.nextInt(12) == 0) {
                    put(d, l, 1, "minecraft:moss_carpet");
                }
            }
        }
    }
}
