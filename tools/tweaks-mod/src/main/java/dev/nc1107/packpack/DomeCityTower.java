package dev.nc1107.packpack;

import dev.nc1107.packpack.DomeCity.Dir;
import dev.nc1107.packpack.DomeCity.Painter;
import dev.nc1107.packpack.DomeCity.Plan;
import dev.nc1107.packpack.DomeCity.Rect;

/**
 * The council tower: the landmark of the first dome, standing on the council hall's roof terrace and reaching up to a
 * few blocks under the top of the glass, so it is the first thing a player sees through the airlock and can be found
 * from anywhere in the dome. A door on each side of its foot, a ladder up through a landing every
 * {@link #LEVEL} blocks, and at the top a glass lantern room round a column of sea lanterns under a stepped copper cap.
 */
final class DomeCityTower implements DomeCity.Piece {

    static final int HALF = 4;
    static final int LEVEL = 6;
    /** The lantern room's walls, then the cap's steps and the rod on its point. */
    static final int LANTERN_ROOM = 4;
    static final int CAP = HALF + 1;
    static final String WALL = DomeCityCivic.WALL;
    static final String PILLAR = DomeCityCivic.PILLAR;
    static final String TRIM = DomeCityCivic.TRIM;
    static final String ROOF = DomeCityCivic.ROOF;
    static final String WINDOW = "minecraft:light_blue_stained_glass";
    static final String ROOM_LIGHT = "minecraft:light[level=11]";

    final Plan plan;
    final Rect rect = new Rect(-HALF, HALF, -HALF, HALF);
    /** The floor of the roof terrace the tower stands on. */
    final int base;
    /** The lantern room's floor. */
    final int lanternFloor;

    DomeCityTower(Plan plan) {
        this.plan = plan;
        base = plan.street + DomeCityCivic.Hall.WALL_TOP;
        int highest = plan.ceilingAt(Math.hypot(HALF, HALF)) - LANTERN_ROOM - CAP - 2;
        int levels = Math.max(1, (highest - base) / LEVEL);
        lanternFloor = base + levels * LEVEL;
        plan.landmarks.put("tower_top", new int[]{0, 0, top()});
    }

    /** The y of the lightning rod on the cap's point. */
    int top() {
        return lanternFloor + LANTERN_ROOM + CAP + 1;
    }

    @Override
    public Rect bounds() {
        return rect;
    }

    private boolean door(int p, int q) {
        return Math.abs(p) == HALF && q == 0 || Math.abs(q) == HALF && p == 0;
    }

    /** The ladder's cell, in a corner clear of the four doors. */
    static int[] ladder() {
        return new int[]{-HALF + 1, -HALF + 1};
    }

    @Override
    public void draw(Painter g) {
        int[] ladder = ladder();
        for (int p = -HALF; p <= HALF; p++) {
            for (int q = -HALF; q <= HALF; q++) {
                boolean corner = Math.abs(p) == HALF && Math.abs(q) == HALF;
                boolean wall = Math.abs(p) == HALF || Math.abs(q) == HALF;
                int along = Math.abs(p) == HALF ? q : p;
                for (int y = base + 1; y < lanternFloor; y++) {
                    int up = y - base;
                    if (!wall) {
                        boolean landing = up % LEVEL == 0;
                        boolean hole = p == ladder[0] && q == ladder[1];
                        g.put(p, y, q, landing && !hole ? "minecraft:dark_oak_planks" : "minecraft:air");
                        continue;
                    }
                    String block;
                    if (corner) {
                        block = PILLAR;
                    } else if (up % LEVEL == 0) {
                        block = TRIM;
                    } else if (Math.abs(along) == 2 && up % LEVEL >= 2 && up % LEVEL <= 4 && up > LEVEL / 2) {
                        block = WINDOW;
                    } else {
                        block = WALL;
                    }
                    g.put(p, y, q, block);
                }
                if (wall) {
                    g.put(p, lanternFloor, q, TRIM);
                } else {
                    g.put(p, lanternFloor, q, p == ladder[0] && q == ladder[1] ? "minecraft:air" : "minecraft:dark_oak_planks");
                }
                if (door(p, q)) {
                    String facing = g.face(outOf(p, q).opposite());
                    g.put(p, base + 1, q, "minecraft:dark_oak_door[facing=" + facing + ",half=lower,hinge=left,open=false]");
                    g.put(p, base + 2, q, "minecraft:dark_oak_door[facing=" + facing + ",half=upper,hinge=left,open=false]");
                }
            }
        }
        for (int y = base + 1; y <= lanternFloor; y++) {
            g.put(ladder[0], y, ladder[1], "minecraft:ladder[facing=" + g.face(Dir.OUT) + "]");
        }
        for (int floor = base; floor < lanternFloor; floor += LEVEL) {
            g.put(1, floor + 3, 1, ROOM_LIGHT);
            g.put(-1, floor + 3, 2, ROOM_LIGHT);
        }
        g.put(1, base + LEVEL - 1, 1, "minecraft:lantern[hanging=true]");
        lanternRoom(g);
    }

    /** Which way out of the tower a wall cell faces. */
    private static Dir outOf(int p, int q) {
        if (p == HALF) {
            return Dir.OUT;
        }
        if (p == -HALF) {
            return Dir.IN;
        }
        return q == HALF ? Dir.SIDE : Dir.BACK;
    }

    /** Glass walls on copper corners round a column of sea lanterns, under a cap stepping in to a lightning rod. */
    private void lanternRoom(Painter g) {
        int floor = lanternFloor;
        int[] ladder = ladder();
        for (int p = -HALF; p <= HALF; p++) {
            for (int q = -HALF; q <= HALF; q++) {
                boolean corner = Math.abs(p) == HALF && Math.abs(q) == HALF;
                boolean wall = Math.abs(p) == HALF || Math.abs(q) == HALF;
                for (int y = floor + 1; y <= floor + LANTERN_ROOM; y++) {
                    String block = corner ? PILLAR : wall ? "minecraft:glass" : p == 0 && q == 0 ? "minecraft:sea_lantern" : "minecraft:air";
                    if (p == ladder[0] && q == ladder[1] && y == floor + 1) {
                        block = "minecraft:air";
                    }
                    g.put(p, y, q, block);
                }
            }
        }
        for (int step = 0; step < CAP; step++) {
            int half = HALF - step;
            for (int p = -half; p <= half; p++) {
                for (int q = -half; q <= half; q++) {
                    g.put(p, floor + LANTERN_ROOM + 1 + step, q, step == 0 ? TRIM : ROOF);
                }
            }
        }
        g.put(0, top(), 0, "minecraft:lightning_rod[facing=up]");
        g.put(2, floor + 1, 0, "handcrafted:dark_oak_bench[facing=" + g.face(Dir.OUT) + ",color=none,shape=single,waterlogged=false]");
        g.put(-2, floor + 1, 0, "handcrafted:dark_oak_bench[facing=" + g.face(Dir.IN) + ",color=none,shape=single,waterlogged=false]");
    }
}
