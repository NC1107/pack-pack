package dev.nc1107.packpack;

import dev.nc1107.packpack.DomeCity.Dir;
import dev.nc1107.packpack.DomeCity.Extra;
import dev.nc1107.packpack.DomeCity.Painter;
import dev.nc1107.packpack.DomeCity.Plan;
import dev.nc1107.packpack.DomeCity.Quarter;
import dev.nc1107.packpack.DomeCityBuildings.Building;
import dev.nc1107.packpack.DomeCityBuildings.Kind;

/**
 * The street furniture of Kelp Landing: one family of warm street lamps with a variant per quarter, lit shop signs and
 * awnings over the store doors, wall lanterns beside every door, benches, bins, planters and bollards, the market
 * stalls of the plaza and the cluster of light round the fountain and the airlock.
 */
final class DomeCityStreet {

    static final String LAMP = "mcwlights:classic_street_lamp";
    static final String DOUBLE_LAMP = "mcwlights:double_street_lamp";
    private static final String[] AWNINGS = {"dustydecorations:burlap_awning", "dustydecorations:white_wool_awning",
            "dustydecorations:brown_wool_awning", "dustydecorations:blue_wool_awning", "dustydecorations:gray_wool_awning"};
    private static final String[] SHOPS = {"General store", "Chandler", "Provisions", "Ropes and tackle", "Tea room",
            "Hardware", "Tailor", "Fishmonger"};

    private DomeCityStreet() {
    }

    /** Whether a cell of the frame is clear of every building, so something may hang or stand in it. */
    static boolean clear(Plan plan, int p, int q) {
        for (Building b : plan.buildings) {
            if (b.rect.contains(p, q)) {
                return false;
            }
        }
        return true;
    }

    /** Whether a cell of the frame lies on a building's front wall: the wall the door is in, corners excluded. */
    static boolean onFrontWall(Building b, int p, int q) {
        boolean alongQ = b.front == Dir.IN || b.front == Dir.OUT;
        int[] d = b.door();
        int wall = alongQ ? d[0] : d[1];
        int at = alongQ ? q : p;
        int lo = alongQ ? b.rect.q0() : b.rect.p0();
        int hi = alongQ ? b.rect.q1() : b.rect.p1();
        return (alongQ ? p : q) == wall && at > lo && at < hi;
    }

    /** The quarter a street spot belongs to: that of the nearest building, the civic one by the plaza. */
    static Quarter quarterAt(Plan plan, int p, int q) {
        if (plan.plaza.grow(8).contains(p, q)) {
            return Quarter.CIVIC;
        }
        Quarter best = Quarter.CIVIC;
        int bestDistance = Integer.MAX_VALUE;
        for (Building b : plan.buildings) {
            int[] c = b.centre();
            int d = Math.abs(c[0] - p) + Math.abs(c[1] - q);
            if (d < bestDistance) {
                bestDistance = d;
                best = b.quarter;
            }
        }
        return best;
    }

    private static void post(Painter g, int street, int p, int q, String block, String facing) {
        g.put(p, street + 1, q, block + "[part=bottom" + facing + ",lit=true]");
        g.put(p, street + 2, q, block + "[part=middle" + facing + ",lit=true]");
        g.put(p, street + 3, q, block + "[part=middle" + facing + ",lit=true]");
        g.put(p, street + 4, q, block + "[part=top" + facing + ",lit=true]");
    }

    /**
     * A street lamp post, four blocks tall, standing on the street: Macaw's classic post for every quarter, the double
     * post by the civic buildings, with a small fitting at its foot that tells the quarters apart.
     */
    static void lampPost(Plan plan, Painter g, int p, int q) {
        Quarter quarter = quarterAt(plan, p, q);
        if (quarter == Quarter.CIVIC) {
            post(g, plan.street, p, q, DOUBLE_LAMP, ",facing=" + g.face(Dir.SIDE));
        } else {
            post(g, plan.street, p, q, LAMP, "");
            footing(plan, g, quarter, p, q);
        }
    }

    private static void footing(Plan plan, Painter g, Quarter quarter, int p, int q) {
        int s = plan.street;
        for (Dir dir : Dir.values()) {
            int fp = p + dir.dp;
            int fq = q + dir.dq;
            if (!"walk".equals(plan.groundAt(fp, fq)) || !clear(plan, fp, fq)) {
                continue;
            }
            switch (quarter) {
                case STORES -> g.put(fp, s + 1, fq, "dustydecorations:burlap_sack[amount=2,facing=" + g.face(dir) + ",waterlogged=false]");
                case WORKS -> g.put(fp, s + 1, fq, "dustydecorations:coiled_rope[facing=" + g.face(dir) + ",waterlogged=false]");
                default -> {
                    g.put(fp, s + 1, fq, "minecraft:spruce_planks");
                    g.put(fp, s + 2, fq, "minecraft:potted_fern");
                }
            }
            return;
        }
    }

    /** The wall lantern a quarter hangs beside its doors. */
    static String wallLantern(Quarter quarter) {
        return switch (quarter) {
            case CIVIC -> "mcwlights:wall_lantern";
            case STORES -> "mcwlights:tavern_wall_lantern";
            case WORKS -> "mcwlights:bell_wall_lantern";
            default -> "mcwlights:covered_wall_lantern";
        };
    }

    static String signLine(Building b) {
        if (b.quarter == Quarter.STORES) {
            return SHOPS[Math.floorMod(b.rect.p0() * 7 + b.rect.q0() * 13, SHOPS.length)];
        }
        return switch (b.kind) {
            case OFFICE -> "Council office";
            case ARCHIVE -> "Records";
            case CLINIC -> "Clinic";
            case DEPOT -> "Depot";
            case WORKSHOP -> "Workshop";
            case PUMPHOUSE -> "Pump house";
            default -> "Residence";
        };
    }

    /**
     * What a building shows the street: a wall lantern either side of the door, a sign above it and, on the stores, an
     * awning, with a bench, a bin or a planter beside the door where the walk is wide enough.
     */
    static void frontage(Plan plan, Painter g, Building b) {
        if (b.kind == Kind.YARD || b.kind == Kind.GREENHOUSE) {
            return;
        }
        int s = plan.street;
        int[] d = b.door();
        int lp = b.front.dq;
        int lq = b.front.dp;
        int fp = d[0] + b.front.dp;
        int fq = d[1] + b.front.dq;
        String facing = g.face(b.front);
        int h = DomeCityGround.hash(d[0], d[1], 11);
        for (int side : new int[]{-2, 2}) {
            int wp = fp + lp * side;
            int wq = fq + lq * side;
            if (clear(plan, wp, wq) && onFrontWall(b, wp - b.front.dp, wq - b.front.dq)) {
                g.put(wp, s + 3, wq, wallLantern(b.quarter) + "[facing=" + facing + "]");
            }
        }
        boolean store = b.quarter == Quarter.STORES;
        if (store) {
            String awning = AWNINGS[Math.floorMod(h, AWNINGS.length)];
            for (int side = -1; side <= 1; side++) {
                int wp = fp + lp * side;
                int wq = fq + lq * side;
                if (clear(plan, wp, wq) && onFrontWall(b, wp - b.front.dp, wq - b.front.dq)) {
                    g.put(wp, s + 3, wq, awning + "[facing=" + facing + ",waterlogged=false]");
                }
            }
        }
        int signY = store ? s + 4 : s + 3;
        if (clear(plan, fp, fq)) {
            g.put(fp, signY, fq, "minecraft:spruce_wall_sign[facing=" + facing + "]");
            g.extra(fp, signY, fq, Extra.sign(b.quarter == Quarter.CIVIC ? "Council" : "Kelp Landing", signLine(b), "", "open?"));
        }
        furniture(plan, g, b, fp, fq, lp, lq, h);
    }

    /** One seat, bin or planter flush against the wall to the side of the door, where the walk is wide enough to pass. */
    private static void furniture(Plan plan, Painter g, Building b, int fp, int fq, int lp, int lq, int h) {
        int s = plan.street;
        int side = h % 2 == 0 ? 3 : -3;
        int p = fp + lp * side;
        int q = fq + lq * side;
        String beyond = plan.groundAt(p + b.front.dp, q + b.front.dq);
        if (!"walk".equals(plan.groundAt(p, q)) || !clear(plan, p, q) || beyond == null || beyond.equals("verge")
                || !onFrontWall(b, p - b.front.dp, q - b.front.dq)) {
            return;
        }
        switch (Math.floorMod(h / 2, 3)) {
            case 0 -> g.put(p, s + 1, q, "handcrafted:dark_oak_bench[facing=" + g.face(b.front) + ",color=none,shape=single,waterlogged=false]");
            case 1 -> g.put(p, s + 1, q, "minecraft:composter[level=0]");
            default -> {
                g.put(p, s + 1, q, "minecraft:spruce_planks");
                g.put(p, s + 2, q, "minecraft:potted_azalea_bush");
            }
        }
    }

    /** A market stall: a counter between posts under an awning, a lantern hung over it and goods on the counter. */
    static boolean stall(Plan plan, Painter g, int cp, int cq, int towardCentre, boolean produce) {
        int s = plan.street;
        int back = -towardCentre;
        for (int p = cp - 1; p <= cp + 1; p++) {
            for (int row = 0; row <= 1; row++) {
                int q = cq + back * row;
                if (!plan.plaza.contains(p, q) || DomeCityProps.underTree(plan, p, q)) {
                    return false;
                }
            }
        }
        String facing = g.face(towardCentre > 0 ? Dir.SIDE : Dir.BACK);
        String awning = produce ? AWNINGS[0] : AWNINGS[3];
        for (int p = cp - 1; p <= cp + 1; p++) {
            for (int row = 0; row <= 1; row++) {
                g.put(p, s + 3, cq + back * row, awning + "[facing=" + facing + ",waterlogged=false]");
            }
        }
        for (int p : new int[]{cp - 1, cp + 1}) {
            for (int row = 0; row <= 1; row++) {
                g.put(p, s + 1, cq + back * row, "minecraft:spruce_fence[waterlogged=false]");
                g.put(p, s + 2, cq + back * row, "minecraft:spruce_fence[waterlogged=false]");
            }
        }
        g.put(cp, s + 1, cq, "minecraft:dark_oak_planks");
        g.put(cp, s + 2, cq, produce ? "dustydecorations:wicker_basket[facing=" + facing + "]"
                : "dustydecorations:vintage_cash_register[facing=" + facing + "]");
        g.put(cp, s + 2, cq + back, "mcwlights:tavern_lantern[hanging=true]");
        return true;
    }

    /** Two stalls either side of the fountain, on the first spots the trees, benches and lamps have left clear. */
    static void stalls(Plan plan, Painter g) {
        int fp = DomeCityProps.fountainP(plan);
        boolean produce = true;
        for (int sign : new int[]{1, -1}) {
            for (int offset : new int[]{9, 10, 8, 11}) {
                if (stall(plan, g, fp, sign * offset, -sign, produce)) {
                    break;
                }
            }
            produce = false;
        }
    }

    /** The double lamps round the fountain and a lantern on its crown: the plaza's warm heart. */
    static void plazaLights(Plan plan, Painter g) {
        int fp = DomeCityProps.fountainP(plan);
        for (int p : new int[]{fp - 4, fp + 4}) {
            for (int q : new int[]{-4, 4}) {
                post(g, plan.street, p, q, DOUBLE_LAMP, ",facing=" + g.face(q < 0 ? Dir.SIDE : Dir.BACK));
            }
        }
        g.put(fp, plan.street + 4, 0, "mcwlights:bell_lantern[hanging=false]");
    }

    /** The airlock's forecourt: double lamps on the corners, a seat, bollards with lanterns lining the way in, planters. */
    static void forecourt(Plan plan, Painter g) {
        int s = plan.street;
        int mp = plan.mouthP();
        int dq = plan.doorQ;
        for (int q : new int[]{dq - 6, dq + 6}) {
            for (int p : new int[]{mp - 6, mp}) {
                post(g, s, p, q, DOUBLE_LAMP, ",facing=" + g.face(Dir.SIDE));
            }
        }
        for (int p = mp - 5; p <= mp - 3; p++) {
            g.put(p, s + 1, dq - 5, "handcrafted:dark_oak_bench[facing=" + g.face(Dir.SIDE) + ",color=none,shape="
                    + DomeCityProps.benchEnd(g, p == mp - 5, p == mp - 3) + ",waterlogged=false]");
        }
        for (int q : new int[]{dq - 3, dq + 3}) {
            for (int p : new int[]{mp - 5, mp - 1}) {
                g.put(p, s + 1, q, "minecraft:polished_deepslate_wall");
                g.put(p, s + 2, q, "mcwlights:covered_lantern[hanging=false]");
            }
        }
        for (int q : new int[]{dq - 5, dq + 5}) {
            g.put(mp - 1, s + 1, q, "minecraft:spruce_planks");
            g.put(mp - 1, s + 2, q, "minecraft:potted_fern");
        }
        g.put(mp - 3, s + 1, dq + 5, "minecraft:composter[level=0]");
    }
}
