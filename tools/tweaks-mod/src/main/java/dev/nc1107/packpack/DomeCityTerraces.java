package dev.nc1107.packpack;

import dev.nc1107.packpack.DomeCity.Canvas;
import dev.nc1107.packpack.DomeCity.Dir;
import dev.nc1107.packpack.DomeCity.Ground;
import dev.nc1107.packpack.DomeCity.Painter;
import dev.nc1107.packpack.DomeCity.Plan;
import dev.nc1107.packpack.DomeCity.Rect;

/**
 * The terraced gardens round the foot of the glass and the canal along their foot. The glass rises almost straight
 * from the street at the dome's edge, so no building fits there: the ground steps up against it instead, two tiers of
 * planted terrace with stone faces, climbed by stairs at the end of every avenue and beside the airlock's forecourt.
 * The way in from the airlock cuts through them, and they keep off the lots of the buildings and parks.
 * <p>
 * The canal is two blocks of water sunk into the ground in a ring just inside the terraces, wherever that ring is open
 * lawn: the streets and the lots break it into reaches. Every cell beside it is ground the plan lays, so the water has
 * nowhere to run.
 */
final class DomeCityTerraces {

    /** How far in from the glass the terraces begin. */
    static final double DEPTH = 8;
    static final int TIER_WIDTH = 3;
    static final int RISE = 3;
    static final int TIERS = 2;
    /** The canal's ring: this far inside the terraces' foot, two wide. */
    static final double CANAL_FROM = 3;
    static final double CANAL_TO = 1;

    private static final String[] FACE = {"minecraft:stone_bricks", "minecraft:stone_bricks", "minecraft:stone_bricks",
            "minecraft:mossy_stone_bricks", "minecraft:cracked_stone_bricks"};

    private DomeCityTerraces() {
    }

    /** Stairs up the terraces: a strip of columns, climbing the way given. */
    record Stair(Rect strip, Dir up) {
    }

    /** The terrace's height over the street in a column, without stairs: 0 where there is none. */
    static int tier(Plan plan, int p, int q) {
        double reach = Math.hypot(p, q);
        if (reach < plan.terraceFrom) {
            return 0;
        }
        for (Ground ground : plan.grounds) {
            if (ground.throughTerraces() && ground.rect().contains(p, q)) {
                return 0;
            }
        }
        if (plan.onLot(p, q, 2)) {
            return 0;
        }
        return Math.min(TIERS, 1 + (int) ((reach - plan.terraceFrom) / TIER_WIDTH)) * RISE;
    }

    /**
     * The height of the top block over the street in a column and, where a stair is, the way it climbs (else null).
     * A stair rises one block a step in front of each tier's face, measured along its middle line so every step runs
     * straight across it; the flights of the tiers run on into one.
     */
    static Top top(Plan plan, int p, int q) {
        int base = tier(plan, p, q);
        for (Stair stair : plan.stairs) {
            Rect s = stair.strip();
            if (!s.contains(p, q)) {
                continue;
            }
            Dir up = stair.up();
            boolean alongP = up == Dir.OUT || up == Dir.IN;
            int mp = alongP ? p : (s.p0() + s.p1()) / 2;
            int mq = alongP ? (s.q0() + s.q1()) / 2 : q;
            // A stair's back is as high as the block it climbs to, so the one in front of a face is level with its top.
            int step = 0;
            for (int k = 1; k <= TIERS * RISE + TIER_WIDTH; k++) {
                step = Math.max(step, tier(plan, mp + up.dp * k, mq + up.dq * k) - k + 1);
            }
            if (step > base) {
                return new Top(step, up);
            }
        }
        return new Top(base, null);
    }

    record Top(int height, Dir stair) {
    }

    /** Whether a column is in a stair's strip or right beside it. */
    static boolean nearStair(Plan plan, int p, int q) {
        for (Stair stair : plan.stairs) {
            if (stair.strip().grow(1).contains(p, q)) {
                return true;
            }
        }
        return false;
    }

    /** Whether a column holds the canal. */
    static boolean canal(Plan plan, int p, int q) {
        double reach = Math.hypot(p, q);
        if (reach < plan.terraceFrom - CANAL_FROM || reach >= plan.terraceFrom - CANAL_TO) {
            return false;
        }
        return plan.groundAt(p, q) == null && !plan.onLot(p, q, 1) && !nearStair(plan, p, q);
    }

    /** Whether a lawn column has the canal beside it, where the plan lays a stone edging. */
    static boolean besideCanal(Plan plan, int p, int q) {
        double reach = Math.hypot(p, q);
        if (reach < plan.terraceFrom - CANAL_FROM - 1.5 || reach >= plan.terraceFrom) {
            return false;
        }
        for (Dir dir : Dir.values()) {
            if (canal(plan, p + dir.dp, q + dir.dq)) {
                return true;
            }
        }
        return false;
    }

    /** The water of the canal, by depth: kelp and seagrass growing from its bed in places. */
    static String canalLayer(int p, int q, int depth) {
        int h = DomeCityGround.hash(p, q, 23) % 10;
        if (h < 2) {
            return depth == 0 ? "minecraft:kelp[age=25]" : "minecraft:kelp_plant";
        }
        if (h < 4 && depth == 1) {
            return "minecraft:seagrass";
        }
        return "minecraft:water";
    }

    /** The terraces and their stairs, drawn over the columns of the canvas. */
    static final class Piece implements DomeCity.Piece {
        final Plan plan;

        Piece(Plan plan) {
            this.plan = plan;
        }

        @Override
        public Rect bounds() {
            int r = (int) Math.ceil(plan.radius);
            return new Rect(-r, r, -r, r);
        }

        @Override
        public void draw(Painter g) {
            Canvas canvas = g.canvas;
            for (int x = canvas.x0; x < canvas.x0 + canvas.sizeX; x++) {
                for (int z = canvas.z0; z < canvas.z0 + canvas.sizeZ; z++) {
                    int p = plan.frame.p(x, z);
                    int q = plan.frame.q(x, z);
                    if (Math.hypot(p, q) >= plan.terraceFrom - TIER_WIDTH && Math.hypot(p, q) <= plan.radius) {
                        column(g, p, q);
                    }
                }
            }
        }

        private void column(Painter g, int p, int q) {
            Top top = top(plan, p, q);
            if (top.height() == 0) {
                return;
            }
            int s = plan.street;
            boolean face = false;
            for (Dir dir : Dir.values()) {
                face |= top(plan, p + dir.dp, q + dir.dq).height() < top.height();
            }
            int h = DomeCityGround.hash(p, q, 29);
            for (int y = s + 1; y < s + top.height(); y++) {
                g.put(p, y, q, top.stair() != null || face ? FACE[DomeCityGround.hash(p * 3 + y, q, 31) % FACE.length] : "minecraft:dirt");
            }
            int y = s + top.height();
            if (top.stair() != null) {
                g.put(p, y, q, "minecraft:stone_brick_stairs[facing=" + g.face(top.stair()) + ",half=bottom,shape=straight,waterlogged=false]");
                return;
            }
            if (face) {
                g.put(p, y, q, h % 7 == 0 ? "minecraft:mossy_stone_bricks" : "minecraft:stone_bricks");
                if (h % 31 == 0 && !nearStair(plan, p, q)) {
                    g.put(p, y + 1, q, "mcwlights:covered_lantern[hanging=false]");
                }
                return;
            }
            g.put(p, y, q, "minecraft:grass_block");
            if (nearStair(plan, p, q)) {
                return;
            }
            int roll = h % 100;
            String plant = roll < 20 ? "minecraft:short_grass" : roll < 26 ? "minecraft:fern" : roll < 30 ? "minecraft:azalea"
                    : roll < 33 ? "minecraft:flowering_azalea" : roll < 36 ? "minecraft:allium" : roll < 39 ? "minecraft:blue_orchid"
                    : roll < 46 ? "minecraft:moss_carpet" : null;
            if (plant != null) {
                g.put(p, y + 1, q, plant);
            }
        }
    }
}
