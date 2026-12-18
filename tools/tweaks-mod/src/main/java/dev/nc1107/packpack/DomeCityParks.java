package dev.nc1107.packpack;

import dev.nc1107.packpack.DomeCity.Dir;
import dev.nc1107.packpack.DomeCity.Painter;
import dev.nc1107.packpack.DomeCity.Plan;
import dev.nc1107.packpack.DomeCity.Rect;
import java.util.SplittableRandom;

/**
 * The green and the water of the first dome's city: the council's kelp tanks, glass columns of water lit from below
 * where the kelp the outpost was named for still grows, and the pocket parks between the buildings with a pond, trees
 * and a seat. Every pool is held in on all four sides and underneath by blocks the plan lays, so no water runs.
 */
final class DomeCityParks {

    static final int TANK = 4;
    static final int TANK_HEIGHT = 4;
    static final String TANK_GLASS = "minecraft:light_blue_stained_glass";
    static final String TANK_FRAME = "minecraft:waxed_oxidized_cut_copper";

    private DomeCityParks() {
    }

    /** A kelp tank: four by four, glass walls on copper corners, two by two of water over sea lanterns. */
    static final class KelpTank implements DomeCity.Piece {
        final Plan plan;
        final Rect rect;

        KelpTank(Plan plan, int p0, int q0) {
            this.plan = plan;
            rect = new Rect(p0, p0 + TANK - 1, q0, q0 + TANK - 1);
        }

        @Override
        public Rect bounds() {
            return rect;
        }

        @Override
        public void draw(Painter g) {
            int s = plan.street;
            for (int p = rect.p0(); p <= rect.p1(); p++) {
                for (int q = rect.q0(); q <= rect.q1(); q++) {
                    boolean edgeP = p == rect.p0() || p == rect.p1();
                    boolean edgeQ = q == rect.q0() || q == rect.q1();
                    if (edgeP || edgeQ) {
                        g.put(p, s, q, "minecraft:dark_prismarine");
                        for (int y = s + 1; y <= s + TANK_HEIGHT; y++) {
                            g.put(p, y, q, edgeP && edgeQ ? TANK_FRAME : TANK_GLASS);
                        }
                        g.put(p, s + TANK_HEIGHT + 1, q, edgeP && edgeQ ? TANK_FRAME : "minecraft:dark_prismarine_slab[type=bottom,waterlogged=false]");
                        continue;
                    }
                    g.put(p, s, q, "minecraft:sea_lantern");
                    boolean kelp = (p - rect.p0() + q - rect.q0()) % 2 == 0;
                    for (int y = s + 1; y <= s + TANK_HEIGHT; y++) {
                        String water = y == s + 1 && !kelp ? "minecraft:sea_pickle[pickles=3,waterlogged=true]" : "minecraft:water";
                        g.put(p, y, q, kelp ? (y == s + TANK_HEIGHT ? "minecraft:kelp[age=25]" : "minecraft:kelp_plant") : water);
                    }
                }
            }
        }
    }

    /**
     * A pocket park on a lot: lawn, a pond sunk into it with a stone edge, a tree or two in the corners away from the
     * street, a bench looking over the pond from the street side and a lamp by the way in.
     */
    static final class Park implements DomeCity.Piece {
        final Plan plan;
        final Rect rect;
        final Dir front;
        final long seed;

        Park(Plan plan, Rect rect, Dir front, long seed) {
            this.plan = plan;
            this.rect = rect;
            this.front = front;
            this.seed = seed;
        }

        @Override
        public Rect bounds() {
            return rect;
        }

        /** The pond: the lot's middle, two in from every side. */
        Rect pond() {
            return new Rect(rect.p0() + 2, rect.p1() - 2, rect.q0() + 2, rect.q1() - 2);
        }

        @Override
        public void draw(Painter g) {
            SplittableRandom random = new SplittableRandom(seed);
            int s = plan.street;
            Rect pond = pond();
            for (int p = rect.p0(); p <= rect.p1(); p++) {
                for (int q = rect.q0(); q <= rect.q1(); q++) {
                    if (pond.contains(p, q)) {
                        boolean kelp = DomeCityGround.hash(p, q, 41) % 4 == 0;
                        g.put(p, s - 1, q, kelp ? "minecraft:kelp_plant" : DomeCityGround.hash(p, q, 43) % 3 == 0 ? "minecraft:seagrass" : "minecraft:water");
                        g.put(p, s, q, kelp ? "minecraft:kelp[age=25]" : "minecraft:water");
                        if (!kelp && DomeCityGround.hash(p, q, 47) % 5 == 0) {
                            g.put(p, s + 1, q, "minecraft:lily_pad");
                        }
                    } else if (pond.grow(1).contains(p, q)) {
                        g.put(p, s, q, DomeCityGround.hash(p, q, 53) % 6 == 0 ? "minecraft:mossy_stone_bricks" : "minecraft:stone_bricks");
                    } else {
                        g.put(p, s, q, "minecraft:grass_block");
                    }
                }
            }
            // The back corners get the trees, the front the seat and the lamp, so the way in stays open.
            Dir back = front.opposite();
            Dir across = front.clockwise();
            int[] backLeft = corner(back, across.opposite());
            int[] backRight = corner(back, across);
            tree(g, backLeft[0], backLeft[1], random.nextBoolean() ? "birch" : "oak");
            if (random.nextBoolean()) {
                tree(g, backRight[0], backRight[1], "azalea");
            }
            int[] frontLeft = corner(front, across.opposite());
            int[] frontRight = corner(front, across);
            DomeCityStreet.post(g, s, frontRight[0], frontRight[1], DomeCityStreet.LAMP, "");
            int bp = frontLeft[0] + across.dp;
            int bq = frontLeft[1] + across.dq;
            g.put(bp, s + 1, bq, "handcrafted:dark_oak_bench[facing=" + g.face(back) + ",color=none,shape=single,waterlogged=false]");
        }

        /** The lawn cell in a corner of the lot, or the middle of a side where one way is zero. */
        private int[] corner(Dir a, Dir b) {
            int p = a.dp + b.dp > 0 ? rect.p1() : a.dp + b.dp < 0 ? rect.p0() : (rect.p0() + rect.p1()) / 2;
            int q = a.dq + b.dq > 0 ? rect.q1() : a.dq + b.dq < 0 ? rect.q0() : (rect.q0() + rect.q1()) / 2;
            return new int[]{p, q};
        }

        /** A small tree on the lawn: a trunk and a round crown that stays inside the lot. */
        private void tree(Painter g, int p, int q, String wood) {
            int s = plan.street;
            int trunk = wood.equals("azalea") ? 3 : 4;
            String log = wood.equals("azalea") ? "minecraft:oak_log[axis=y]" : "minecraft:" + wood + "_log[axis=y]";
            String leaves = wood.equals("azalea") ? "minecraft:flowering_azalea_leaves" : "minecraft:" + wood + "_leaves";
            leaves += "[persistent=true,distance=1,waterlogged=false]";
            for (int y = s + 1; y <= s + trunk; y++) {
                g.put(p, y, q, log);
            }
            for (int y = s + trunk - 1; y <= s + trunk + 1; y++) {
                int spread = y == s + trunk + 1 ? 0 : 1;
                for (int dp = -spread; dp <= spread; dp++) {
                    for (int dq = -spread; dq <= spread; dq++) {
                        if ((dp != 0 || dq != 0 || y > s + trunk) && rect.contains(p + dp, q + dq)) {
                            g.put(p + dp, y, q + dq, leaves);
                        }
                    }
                }
            }
        }
    }

    /**
     * Trees on the open lawn the districts leave between their lots and the canal, on a loose grid, each only where
     * its whole crown has lawn under it, so the lawns read as parkland and no tree stands in a street or a doorway.
     */
    static final class Grove implements DomeCity.Piece {
        static final int SPACING = 4;
        static final int CROWN = 2;
        private static final String[] WOODS = {"oak", "birch", "oak", "spruce", "azalea"};
        final Plan plan;

        Grove(Plan plan) {
            this.plan = plan;
        }

        @Override
        public Rect bounds() {
            int r = (int) Math.ceil(plan.radius);
            return new Rect(-r, r, -r, r);
        }

        /** Whether a tree stands with its trunk on this cell. */
        boolean treeAt(int p, int q) {
            // Trunks on a grid as far apart as a crown is wide, so no crown grows into the next trunk; a third left out.
            if (Math.floorMod(p, SPACING) != 2 || Math.floorMod(q, SPACING) != 2 || DomeCityGround.hash(p, q, 61) % 3 == 0) {
                return false;
            }
            double reach = Math.hypot(p, q);
            if (reach > plan.terraceFrom - DomeCityTerraces.CANAL_FROM || reach < plan.plaza.p1()
                    || plan.ceilingAt(reach + CROWN) - plan.street < 9) {
                return false;
            }
            for (int dp = -CROWN; dp <= CROWN; dp++) {
                for (int dq = -CROWN; dq <= CROWN; dq++) {
                    int cp = p + dp;
                    int cq = q + dq;
                    if (plan.groundAt(cp, cq) != null || plan.onLot(cp, cq, 1) || DomeCityTerraces.canal(plan, cp, cq)
                            || DomeCityTerraces.nearStair(plan, cp, cq)) {
                        return false;
                    }
                }
            }
            return true;
        }

        @Override
        public void draw(Painter g) {
            DomeCity.Canvas c = g.canvas;
            for (int x = c.x0 - CROWN; x < c.x0 + c.sizeX + CROWN; x++) {
                for (int z = c.z0 - CROWN; z < c.z0 + c.sizeZ + CROWN; z++) {
                    int p = plan.frame.p(x, z);
                    int q = plan.frame.q(x, z);
                    if (treeAt(p, q)) {
                        tree(g, p, q, WOODS[DomeCityGround.hash(p, q, 67) % WOODS.length]);
                    }
                }
            }
        }

        private void tree(Painter g, int p, int q, String wood) {
            int s = plan.street;
            boolean azalea = wood.equals("azalea");
            int trunk = azalea ? 3 : 4 + DomeCityGround.hash(p, q, 71) % 2;
            String log = "minecraft:" + (azalea ? "oak" : wood) + "_log[axis=y]";
            String leaves = "minecraft:" + (azalea ? "flowering_azalea" : wood) + "_leaves[persistent=true,distance=1,waterlogged=false]";
            for (int y = s + 1; y <= s + trunk; y++) {
                g.put(p, y, q, log);
            }
            for (int y = s + trunk - 1; y <= s + trunk + 2; y++) {
                int spread = y >= s + trunk + 1 ? 1 : CROWN;
                for (int dp = -spread; dp <= spread; dp++) {
                    for (int dq = -spread; dq <= spread; dq++) {
                        boolean cornerCut = spread == CROWN && Math.abs(dp) == CROWN && Math.abs(dq) == CROWN;
                        boolean top = y == s + trunk + 2 && Math.abs(dp) + Math.abs(dq) > 1;
                        if ((dp == 0 && dq == 0 && y <= s + trunk) || cornerCut || top) {
                            continue;
                        }
                        g.put(p + dp, y, q + dq, leaves);
                    }
                }
            }
        }
    }
}
