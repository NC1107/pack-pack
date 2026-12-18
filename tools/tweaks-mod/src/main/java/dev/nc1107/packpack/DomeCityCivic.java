package dev.nc1107.packpack;

import dev.nc1107.packpack.DomeCity.Dir;
import dev.nc1107.packpack.DomeCity.Extra;
import dev.nc1107.packpack.DomeCity.Painter;
import dev.nc1107.packpack.DomeCity.Plan;
import dev.nc1107.packpack.DomeCity.Rect;

/**
 * The council hall in the middle of the first dome, and the spire beside it on Council Way's line: the hall is where
 * the outpost was run from, the spire's lit lantern room is what a player sees down the street from the airlock.
 */
final class DomeCityCivic {

    static final String WALL = "minecraft:calcite";
    static final String PILLAR = "minecraft:polished_deepslate";
    static final String TRIM = "minecraft:dark_prismarine";
    static final String ROOF = "minecraft:oxidized_cut_copper";
    static final String GLASS = "minecraft:light_blue_stained_glass_pane";
    static final String LIGHT = "minecraft:light[level=13]";
    static final int SPIRE_HEIGHT = 18;

    private DomeCityCivic() {
    }

    /** The council hall: a nine-high chamber under a records floor, its roof a terrace round the council tower. */
    static final class Hall implements DomeCity.Piece {
        static final int HALF = 9;
        static final int CHAMBER_TOP = 10;
        static final int WALL_TOP = 15;
        final Plan plan;
        final Rect rect = new Rect(-HALF, HALF, -HALF, HALF);

        Hall(Plan plan) {
            this.plan = plan;
        }

        @Override
        public Rect bounds() {
            return rect;
        }

        @Override
        public void draw(Painter g) {
            int s = plan.street;
            for (int p = -HALF; p <= HALF; p++) {
                for (int q = -HALF; q <= HALF; q++) {
                    boolean wall = Math.abs(p) == HALF || Math.abs(q) == HALF;
                    if (!wall) {
                        g.put(p, s, q, (Math.abs(p) + Math.abs(q)) % 4 == 0 ? TRIM : "minecraft:polished_deepslate");
                        g.put(p, s + CHAMBER_TOP, q, "minecraft:dark_oak_planks");
                        g.put(p, s + WALL_TOP, q, ROOF);
                        continue;
                    }
                    int along = Math.abs(p) == HALF ? q : p;
                    boolean pillar = Math.floorMod(along, 3) == 0;
                    for (int y = s; y <= s + WALL_TOP; y++) {
                        int up = y - s;
                        String block;
                        if (pillar || up == 1) {
                            block = PILLAR;
                        } else if (up == CHAMBER_TOP || up == WALL_TOP) {
                            block = TRIM;
                        } else if ((up >= 3 && up <= 8) || (up >= 12 && up <= 13)) {
                            block = paneAlong(g, Math.abs(p) == HALF);
                        } else {
                            block = WALL;
                        }
                        g.put(p, y, q, block);
                    }
                }
            }
            roofTerrace(g, s);
            // The way in from the plaza, and the one from the spire's walk.
            for (int y = s + 1; y <= s + 4; y++) {
                for (int q = -1; q <= 1; q++) {
                    g.put(HALF, y, q, "minecraft:air");
                }
                for (int p = -1; p <= 1; p++) {
                    g.put(p, y, -HALF, "minecraft:air");
                }
            }
            g.put(HALF, s + 4, 0, "minecraft:lantern[hanging=true]");
            chamber(g, s);
            records(g, s + CHAMBER_TOP);
        }

        private String paneAlong(Painter g, boolean alongQ) {
            Dir a = alongQ ? Dir.SIDE : Dir.OUT;
            String f1 = g.face(a);
            String f2 = g.face(a.opposite());
            StringBuilder state = new StringBuilder(GLASS).append('[');
            String[] faces = {"north", "east", "south", "west"};
            for (int i = 0; i < 4; i++) {
                state.append(faces[i]).append('=').append(faces[i].equals(f1) || faces[i].equals(f2)).append(i < 3 ? "," : "");
            }
            return state.append(']').toString();
        }

        /**
         * The roof is a terrace round the foot of the council tower: a parapet with gaps where the bridges come in,
         * planters with azaleas in three corners and the hatch of the ladder up from the records in the fourth.
         */
        private void roofTerrace(Painter g, int s) {
            int y = s + WALL_TOP + 1;
            for (int p = -HALF; p <= HALF; p++) {
                for (int q = -HALF; q <= HALF; q++) {
                    boolean edge = Math.abs(p) == HALF || Math.abs(q) == HALF;
                    if (edge && !bridgeLands(p, q)) {
                        g.put(p, y, q, Math.floorMod(p + q, 2) == 0 ? TRIM : "minecraft:dark_prismarine_slab[type=bottom,waterlogged=false]");
                    }
                }
            }
            for (int[] corner : new int[][]{{1, 1}, {1, -1}, {-1, -1}}) {
                for (int dp = 0; dp <= 1; dp++) {
                    for (int dq = 0; dq <= 1; dq++) {
                        int p = corner[0] * (HALF - 1 - dp);
                        int q = corner[1] * (HALF - 1 - dq);
                        g.put(p, y, q, "minecraft:moss_block");
                        g.put(p, y + 1, q, dp == dq ? "minecraft:flowering_azalea" : "minecraft:azalea");
                    }
                }
            }
            for (int q : new int[]{-5, 5}) {
                g.put(HALF - 1, y, q, "handcrafted:dark_oak_bench[facing=" + g.face(Dir.IN) + ",color=none,shape=single,waterlogged=false]");
            }
        }

        /** Whether a cell of the hall's top edge is where a bridge's deck comes in, so the parapet leaves it open. */
        private boolean bridgeLands(int p, int q) {
            for (Dir dir : Dir.values()) {
                if (DomeCityBridges.deckAt(plan, p + dir.dp, q + dir.dq) && !rect.contains(p + dir.dp, q + dir.dq)) {
                    return true;
                }
            }
            return false;
        }

        /**
         * The chamber: a horseshoe of tables facing a dais on the far wall, with the last session's minutes on its
         * lectern, banners over it and chandeliers on chains.
         */
        private void chamber(Painter g, int s) {
            int y = s + 1;
            for (int q = -7; q <= 7; q++) {
                for (int p = -8; p <= -7; p++) {
                    g.put(p, s + 1, q, "minecraft:dark_oak_planks");
                }
            }
            String table = "handcrafted:dark_oak_table[color=cyan,shape=single]";
            for (int p = -3; p <= 5; p++) {
                g.put(p, y, -5, table);
                g.put(p, y, 5, table);
                if (p % 2 == 1 || p == 4) {
                    continue;
                }
                g.put(p, y, -6, "handcrafted:dark_oak_chair[facing=" + g.face(Dir.SIDE) + ",color=cyan]");
                g.put(p, y, 6, "handcrafted:dark_oak_chair[facing=" + g.face(Dir.BACK) + ",color=cyan]");
            }
            for (int q = -4; q <= 4; q++) {
                g.put(-3, y, q, table);
                if (Math.floorMod(q, 2) == 0 && q != 0) {
                    g.put(-4, y, q, "handcrafted:dark_oak_chair[facing=" + g.face(Dir.OUT) + ",color=cyan]");
                }
            }
            for (int p = -2; p <= 6; p++) {
                for (int q = -3; q <= 3; q++) {
                    g.put(p, y, q, Math.abs(q) == 3 ? "minecraft:light_blue_carpet" : "minecraft:cyan_carpet");
                }
            }
            for (int p = 7; p <= 8; p++) {
                for (int q = -1; q <= 1; q++) {
                    g.put(p, y, q, "minecraft:air");
                }
            }
            // The dais.
            g.put(-7, s + 2, 0, "minecraft:lectern[facing=" + g.face(Dir.OUT) + ",has_book=true,powered=false]");
            g.extra(-7, s + 2, 0, Extra.book("Minutes of the Last Session",
                    "Council outpost " + plan.site.name() + ".\nLast session.\n\nPresent: all who are left.",
                    "The pumps on the works side failed again in the night. The deep water is rising faster than they can lift it.",
                    "Resolved: the outpost is closed. Every hand goes home by the tube while the tube still holds.",
                    "Resolved: the airlock stays keyed to council cards, so any of ours who come later can get in, and out.",
                    "The stores are left as they stand. Whoever comes, take what you need and carry word home.",
                    "Session closed. The lamps are left burning."));
            for (int q : new int[]{-5, -2, 2, 5}) {
                g.put(-8, s + 2, q, "handcrafted:dark_oak_chair[facing=" + g.face(Dir.OUT) + ",color=blue]");
            }
            for (int q : new int[]{-4, 4}) {
                g.put(-HALF + 1, s + 7, q, "minecraft:cyan_wall_banner[facing=" + g.face(Dir.OUT) + "]");
            }
            g.put(-HALF + 1, s + 7, 0, "minecraft:light_blue_wall_banner[facing=" + g.face(Dir.OUT) + "]");
            for (int[] c : new int[][]{{-3, -3}, {-3, 3}, {4, -3}, {4, 3}}) {
                g.put(c[0], s + CHAMBER_TOP - 1, c[1], "minecraft:chain[axis=y]");
                g.put(c[0], s + CHAMBER_TOP - 2, c[1], "minecraft:chain[axis=y]");
                g.put(c[0], s + CHAMBER_TOP - 3, c[1], "minecraft:lantern[hanging=true]");
            }
            for (int p = -6; p <= 7; p += 4) {
                for (int q = -6; q <= 6; q += 4) {
                    g.put(p, s + 6, q, LIGHT);
                }
            }
            g.put(-HALF + 1, s + CHAMBER_TOP - 1, -HALF + 1, "minecraft:cobweb");
            g.put(HALF - 1, s + CHAMBER_TOP - 1, HALF - 1, "minecraft:cobweb");
            // The ladder up to the records and on through the roof, in the corner behind the dais.
            for (int y2 = s + 1; y2 <= s + WALL_TOP; y2++) {
                g.put(-HALF + 1, y2, HALF - 1, "minecraft:ladder[facing=" + g.face(Dir.OUT) + "]");
            }
        }

        /** The records floor: shelves round the walls, desks, the council's own chest. */
        private void records(Painter g, int floor) {
            int y = floor + 1;
            for (int p = -HALF + 1; p <= HALF - 1; p++) {
                for (int q : new int[]{-HALF + 1, HALF - 1}) {
                    if (Math.floorMod(p, 3) != 0 && !(p == -HALF + 1 && q == HALF - 1) && !(p == -HALF + 2 && q == HALF - 1)) {
                        g.put(p, y, q, "minecraft:bookshelf");
                        g.put(p, y + 1, q, "minecraft:bookshelf");
                    }
                }
            }
            for (int p = -4; p <= 4; p += 4) {
                g.put(p, y, -2, "handcrafted:dark_oak_desk[facing=" + g.face(Dir.SIDE) + ",color=none]");
                g.put(p, y, -3, "handcrafted:dark_oak_chair[facing=" + g.face(Dir.SIDE) + ",color=none]");
                g.put(p, y, 2, "handcrafted:dark_oak_desk[facing=" + g.face(Dir.BACK) + ",color=none]");
                g.put(p, y, 3, "handcrafted:dark_oak_chair[facing=" + g.face(Dir.BACK) + ",color=none]");
            }
            g.put(HALF - 1, y, 0, "minecraft:chest[facing=" + g.face(Dir.IN) + ",type=single]");
            g.extra(HALF - 1, y, 0, Extra.loot(DomeCity.CITY_LOOT));
            g.put(HALF - 1, y, 2, "minecraft:cartography_table");
            g.put(HALF - 1, y, -2, "handcrafted:dark_oak_drawer[facing=" + g.face(Dir.IN) + ",shape=single,type=3]");
            g.put(0, floor + 4, 0, "minecraft:lantern[hanging=true]");
            for (int p = -6; p <= 6; p += 4) {
                for (int q = -6; q <= 6; q += 6) {
                    g.put(p, floor + 3, q, LIGHT);
                }
            }
        }
    }

    /**
     * The spire: an open arcade over Council Way's last stretch, a shaft over it and a lit lantern room at the top,
     * stepped in to a copper point. A covered walk joins it to the hall's side door.
     */
    static final class Spire implements DomeCity.Piece {
        final Plan plan;
        final Rect rect;
        final int height;

        Spire(Plan plan) {
            this.plan = plan;
            rect = plan.spire;
            int ceiling = plan.ceilingAt(rect.reach()) - plan.street;
            // Kept short of the council tower, which is what stands over the city.
            height = Math.min(SPIRE_HEIGHT, ceiling - 9);
            plan.landmarks.put("spire_top", new int[]{0, plan.doorQ, plan.street + height + 9});
        }

        @Override
        public Rect bounds() {
            return Rect.of(rect.p0(), rect.p1(), rect.q0(), -Hall.HALF);
        }

        @Override
        public void draw(Painter g) {
            int s = plan.street;
            int q0 = rect.q0();
            int q1 = rect.q1();
            for (int p = rect.p0(); p <= rect.p1(); p++) {
                for (int q = q0; q <= q1; q++) {
                    boolean edge = p == rect.p0() || p == rect.p1() || q == q0 || q == q1;
                    boolean corner = (p == rect.p0() || p == rect.p1()) && (q == q0 || q == q1);
                    g.put(p, s, q, edge ? TRIM : "minecraft:polished_deepslate");
                    if (corner) {
                        for (int y = s + 1; y <= s + 5; y++) {
                            g.put(p, y, q, PILLAR);
                        }
                    }
                    g.put(p, s + 6, q, edge ? TRIM : "minecraft:dark_prismarine");
                    for (int y = s + 7; y <= s + height; y++) {
                        int up = y - s;
                        String block = corner ? PILLAR : !edge ? "minecraft:air"
                                : (up % 6 == 0 ? TRIM : (up % 6 >= 2 && up % 6 <= 4 && !corner && (p == 0 || q == plan.doorQ)) ? "minecraft:iron_bars" : WALL);
                        g.put(p, y, q, block);
                    }
                }
            }
            // The lantern room.
            int base = s + height + 1;
            for (int p = rect.p0(); p <= rect.p1(); p++) {
                for (int q = q0; q <= q1; q++) {
                    boolean edge = p == rect.p0() || p == rect.p1() || q == q0 || q == q1;
                    boolean corner = (p == rect.p0() || p == rect.p1()) && (q == q0 || q == q1);
                    g.put(p, base - 1, q, TRIM);
                    for (int y = base; y <= base + 3; y++) {
                        g.put(p, y, q, corner ? PILLAR : edge ? "minecraft:glass" : (Math.abs(p) <= 1 && Math.abs(q - plan.doorQ) <= 1 ? "minecraft:sea_lantern" : "minecraft:air"));
                    }
                }
            }
            for (int step = 0; step <= 3; step++) {
                int half = 3 - step;
                for (int p = -half; p <= half; p++) {
                    for (int q = plan.doorQ - half; q <= plan.doorQ + half; q++) {
                        g.put(p, base + 4 + step, q, step == 0 ? TRIM : ROOF);
                    }
                }
            }
            g.put(0, base + 8, plan.doorQ, "minecraft:lightning_rod[facing=up]");
            // The arcade: a memorial plinth in the middle and the notice the staff left.
            g.put(0, s + 1, plan.doorQ, "minecraft:polished_deepslate");
            g.put(0, s + 2, plan.doorQ, "minecraft:polished_deepslate_wall");
            g.put(0, s + 3, plan.doorQ, "minecraft:lantern[hanging=false]");
            g.put(1, s + 1, plan.doorQ, "minecraft:spruce_wall_sign[facing=" + g.face(Dir.OUT) + "]");
            g.extra(1, s + 1, plan.doorQ, Extra.sign("OUTPOST CLOSED", "by order of", "the Council", "hall: ahead right"));
            g.put(0, s + 5, plan.doorQ, LIGHT);
            walk(g, s);
        }

        /** A roofed walk on pillars from the spire to the hall's side door. */
        private void walk(Painter g, int s) {
            for (int q = rect.q1() + 1; q < -Hall.HALF; q++) {
                for (int p = -2; p <= 2; p++) {
                    g.put(p, s, q, Math.abs(p) == 2 ? TRIM : WALL);
                    boolean pillar = Math.abs(p) == 2 && Math.floorMod(q - rect.q1(), 3) == 0;
                    if (pillar) {
                        for (int y = s + 1; y <= s + 4; y++) {
                            g.put(p, y, q, PILLAR);
                        }
                    }
                    g.put(p, s + 5, q, Math.abs(p) == 2 ? TRIM : "minecraft:dark_prismarine_slab[type=bottom]");
                }
                g.put(0, s + 4, q, Math.floorMod(q, 4) == 0 ? "minecraft:lantern[hanging=true]" : "minecraft:air");
            }
        }
    }
}
