package dev.nc1107.packpack;

import dev.nc1107.packpack.DomeCity.Dir;
import dev.nc1107.packpack.DomeCity.Extra;
import dev.nc1107.packpack.DomeCity.Painter;
import dev.nc1107.packpack.DomeCity.Plan;
import dev.nc1107.packpack.DomeCity.Rect;
import dev.nc1107.packpack.DomeCityBuildings.Building;
import java.util.ArrayList;
import java.util.List;

/**
 * What stands in the first dome's streets: lamp posts along the walks, the fountain pool and benches of the plaza,
 * trees in planters, the signs at the airlock and the grass and moss that took the lawns and road edges once nobody
 * kept them.
 */
final class DomeCityProps {

    static final int LAMP_SPACING = 9;

    private DomeCityProps() {
    }

    /** A sign's rotation for a way in the frame: 0 faces south, then a sixteenth of a turn clockwise per step. */
    static int rotation(Painter g, Dir facing) {
        return switch (g.face(facing)) {
            case "south" -> 0;
            case "west" -> 4;
            case "north" -> 8;
            default -> 12;
        };
    }

    static void lay(Plan plan) {
        List<int[]> lamps = lampSites(plan);
        plan.pieces.add(new Piece(Rect.of(-(int) plan.radius, (int) plan.radius, -(int) plan.radius, (int) plan.radius)) {
            @Override
            public void draw(Painter g) {
                overgrowth(plan, g);
                for (int[] lamp : lamps) {
                    DomeCityStreet.lampPost(plan, g, lamp[0], lamp[1]);
                }
            }
        });
        plan.pieces.add(new Piece(Rect.of(-(int) plan.radius, (int) plan.radius, -(int) plan.radius, (int) plan.radius)) {
            @Override
            public void draw(Painter g) {
                for (Building b : plan.buildings) {
                    DomeCityStreet.frontage(plan, g, b);
                }
            }
        });
        plan.pieces.add(new Piece(plan.plaza) {
            @Override
            public void draw(Painter g) {
                plaza(plan, g);
            }
        });
        plan.pieces.add(new Piece(Rect.of(plan.mouthP() - 7, plan.doorP, plan.doorQ - 7, plan.doorQ + 7)) {
            @Override
            public void draw(Painter g) {
                forecourt(plan, g);
            }
        });
        plan.landmarks.put("lamps", new int[]{lamps.size()});
        plan.landmarks.put("fountain", new int[]{fountainP(plan), 0});
    }

    abstract static class Piece implements DomeCity.Piece {
        final Rect bounds;

        Piece(Rect bounds) {
            this.bounds = bounds;
        }

        @Override
        public Rect bounds() {
            return bounds;
        }
    }

    /**
     * Posts on the outer edge of every walk, at least {@link #LAMP_SPACING} apart, none in front of a door, in the
     * airlock's mouth or on the plaza.
     */
    static List<int[]> lampSites(Plan plan) {
        List<int[]> doors = new ArrayList<>();
        for (Building b : plan.buildings) {
            int[] d = b.door();
            doors.add(new int[]{d[0] + b.front.dp, d[1] + b.front.dq});
            if (b.quarter == DomeCity.Quarter.CIVIC) {
                int[] back = b.backDoor();
                doors.add(new int[]{back[0] - b.front.dp, back[1] - b.front.dq});
            }
        }
        List<int[]> sites = new ArrayList<>();
        int r = (int) plan.radius - 3;
        for (int p = -r; p <= r; p++) {
            for (int q = -r; q <= r; q++) {
                if (Math.hypot(p, q) > plan.radius - 4 || !"walk".equals(plan.groundAt(p, q))) {
                    continue;
                }
                boolean edge = false;
                for (Dir dir : Dir.values()) {
                    String next = plan.groundAt(p + dir.dp, q + dir.dq);
                    if (next == null || next.equals("verge")) {
                        edge = true;
                    }
                }
                if (!edge || Math.abs(q - plan.doorQ) <= 7 && p >= plan.mouthP() - 8) {
                    continue;
                }
                boolean clear = true;
                for (int[] door : doors) {
                    if (Math.abs(door[0] - p) <= 2 && Math.abs(door[1] - q) <= 2) {
                        clear = false;
                    }
                }
                for (Building b : plan.buildings) {
                    if (b.rect.grow(1).contains(p, q)) {
                        clear = false;
                    }
                }
                for (int[] site : sites) {
                    if (Math.max(Math.abs(site[0] - p), Math.abs(site[1] - q)) < LAMP_SPACING) {
                        clear = false;
                        break;
                    }
                }
                if (clear) {
                    sites.add(new int[]{p, q});
                }
            }
        }
        return sites;
    }

    /** Short grass, ferns and the odd flower on open lawn, moss creeping over the edges of walks and roads. */
    static void overgrowth(Plan plan, Painter g) {
        DomeCity.Canvas canvas = g.canvas;
        for (int x = canvas.x0; x < canvas.x0 + canvas.sizeX; x++) {
            for (int z = canvas.z0; z < canvas.z0 + canvas.sizeZ; z++) {
                int p = plan.frame.p(x, z);
                int q = plan.frame.q(x, z);
                if (Math.hypot(p, q) > plan.radius - 2 || !"minecraft:air".equals(canvas.get(x, plan.street + 1, z))) {
                    continue;
                }
                String below = canvas.get(x, plan.street, z);
                int h = DomeCityGround.hash(p, q, 7) % 100;
                if ("minecraft:grass_block".equals(below)) {
                    String plant = h < 22 ? "minecraft:short_grass" : h < 27 ? "minecraft:fern" : h < 29 ? "minecraft:dandelion"
                            : h < 30 ? "minecraft:cornflower" : h < 36 ? "minecraft:moss_carpet" : null;
                    if (plant != null) {
                        canvas.set(x, plan.street + 1, z, plant);
                    }
                } else if (below != null && below.contains("stone_bricks") && h < 9) {
                    canvas.set(x, plan.street + 1, z, "minecraft:moss_carpet");
                }
            }
        }
    }

    /** A bench's end piece, the other way round where the frame is mirrored. */
    static String benchEnd(Painter g, boolean low, boolean high) {
        if (!low && !high) {
            return "middle";
        }
        return low != g.frame.mirrored ? "left" : "right";
    }

    static int fountainP(Plan plan) {
        return (DomeCityCivic.Hall.HALF + plan.plaza.p1()) / 2 + 1;
    }

    /** The fountain pool in front of the hall, benches round it and trees in planters at the plaza's corners. */
    static void plaza(Plan plan, Painter g) {
        int s = plan.street;
        int fp = fountainP(plan);
        for (int p = fp - 3; p <= fp + 3; p++) {
            for (int q = -3; q <= 3; q++) {
                boolean rim = Math.abs(p - fp) == 3 || Math.abs(q) == 3;
                if (rim) {
                    g.put(p, s + 1, q, "minecraft:dark_prismarine_slab[type=bottom]");
                } else if (p == fp && q == 0) {
                    g.put(p, s, q, "minecraft:prismarine_bricks");
                } else {
                    // Still water a block deep: the pumps that fed the jets failed, the basin kept what was in it.
                    g.put(p, s - 1, q, "minecraft:prismarine_bricks");
                    g.put(p, s, q, DomeCityGround.hash(p, q, 3) % 4 == 0 ? "minecraft:seagrass" : "minecraft:water");
                    if (DomeCityGround.hash(p, q, 5) % 5 == 0) {
                        g.put(p, s + 1, q, "minecraft:lily_pad");
                    }
                }
            }
        }
        g.put(fp, s + 1, 0, "minecraft:prismarine_bricks");
        g.put(fp, s + 2, 0, "minecraft:prismarine_wall");
        g.put(fp, s + 3, 0, "minecraft:prismarine_wall");
        for (int q : new int[]{-5, 5}) {
            for (int p = fp - 1; p <= fp + 1; p++) {
                Dir facing = q < 0 ? Dir.SIDE : Dir.BACK;
                g.put(p, s + 1, q, "handcrafted:dark_oak_bench[facing=" + g.face(facing) + ",color=none,shape="
                        + benchEnd(g, p == fp - 1, p == fp + 1) + ",waterlogged=false]");
            }
        }
        for (int[] c : treeSpots(plan)) {
            planterTree(g, s, c[0], c[1]);
        }
        DomeCityStreet.plazaLights(plan, g);
        DomeCityStreet.stalls(plan, g);
    }

    private static final int TREE_INSET = 3;

    /** The plaza's tree planters, one in each corner but the one the airlock's way would run into. */
    static List<int[]> treeSpots(Plan plan) {
        int t = TREE_INSET;
        List<int[]> spots = new ArrayList<>(List.of(new int[]{plan.plaza.p1() - t, plan.plaza.q1() - t},
                new int[]{plan.plaza.p0() + t, plan.plaza.q1() - t}, new int[]{plan.plaza.p0() + t, plan.plaza.q0() + t}));
        if (plan.plaza.q0() + t < plan.doorQ - 5) {
            spots.add(new int[]{plan.plaza.p1() - t, plan.plaza.q0() + t});
        }
        return spots;
    }

    /** Whether a plaza cell is in a planter or the canopy over one. */
    static boolean underTree(Plan plan, int p, int q) {
        for (int[] c : treeSpots(plan)) {
            if (Math.abs(p - c[0]) <= 2 && Math.abs(q - c[1]) <= 2) {
                return true;
            }
        }
        return false;
    }

    static void planterTree(Painter g, int s, int p, int q) {
        for (int dp = -1; dp <= 1; dp++) {
            for (int dq = -1; dq <= 1; dq++) {
                g.put(p + dp, s + 1, q + dq, dp == 0 && dq == 0 ? "minecraft:grass_block" : "minecraft:dark_prismarine");
                g.put(p + dp, s, q + dq, "minecraft:dirt");
            }
        }
        for (int y = s + 2; y <= s + 6; y++) {
            g.put(p, y, q, "minecraft:oak_log[axis=y]");
        }
        for (int y = s + 5; y <= s + 8; y++) {
            int spread = y <= s + 6 ? 2 : 1;
            for (int dp = -spread; dp <= spread; dp++) {
                for (int dq = -spread; dq <= spread; dq++) {
                    if (Math.abs(dp) + Math.abs(dq) > spread + 1 || (dp == 0 && dq == 0 && y <= s + 6)) {
                        continue;
                    }
                    g.put(p + dp, y, q + dq, "minecraft:oak_leaves[persistent=true,distance=1,waterlogged=false]");
                }
            }
        }
    }

    /** The airlock's forecourt: the dome's name and the way to the hall, the first things a player reads. */
    static void forecourt(Plan plan, Painter g) {
        int s = plan.street;
        int mp = plan.mouthP();
        int sp = mp - 2;
        int sq = plan.doorQ + 4;
        g.put(sp, s + 1, sq, "minecraft:polished_deepslate_wall");
        g.put(sp, s + 2, sq, "minecraft:spruce_sign[rotation=" + rotation(g, Dir.OUT) + "]");
        g.extra(sp, s + 2, sq, Extra.sign(plan.site.name(), "Council outpost", "Council Way", "to the hall"));
        g.put(sp, s + 1, plan.doorQ - 4, "minecraft:polished_deepslate_wall");
        g.put(sp, s + 2, plan.doorQ - 4, "minecraft:spruce_sign[rotation=" + rotation(g, Dir.OUT) + "]");
        g.extra(sp, s + 2, plan.doorQ - 4, Extra.sign("Airlock 1", "council cards", "only", ""));
        DomeCityStreet.forecourt(plan, g);
        // Luggage left on the forecourt: they went home in a hurry.
        g.put(mp - 4, s + 1, plan.doorQ + 5, "minecraft:barrel[facing=up,open=false]");
        g.put(mp - 5, s + 1, plan.doorQ + 5, "minecraft:barrel[facing=" + g.face(Dir.SIDE) + ",open=false]");
        g.put(mp - 4, s + 2, plan.doorQ + 5, "minecraft:barrel[facing=up,open=false]");
    }
}
