package dev.nc1107.packpack;

import dev.nc1107.packpack.DomeCity.Dir;
import dev.nc1107.packpack.DomeCity.Extra;
import dev.nc1107.packpack.DomeCityRooms.Item;
import dev.nc1107.packpack.DomeCityRooms.Room;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.SplittableRandom;

/**
 * The records hall: shelves in tall rows with a gap to cross at, a card catalogue and map cabinet against the walls, a
 * restoration bench with its jars, reading tables each with a lamp over a pool of dim light, a ladder on the stacks
 * and a shelf or two that came down. Every piece is only placed where the room stays walkable from the door.
 */
final class DomeCityRoomsArchive {

    private static final String LIGHT = "minecraft:light[level=9]";
    private static final String DIM_LIGHT = "minecraft:light[level=7]";

    private final Room room;
    private final DomeCity.Painter g;
    private final DomeCityBuildings.Building building;
    private final SplittableRandom random;
    private final String wood;
    private final int y;
    private final boolean[][] solid;
    private final int[] entry;
    private final String accent;
    private final List<int[]> tableCells = new ArrayList<>();
    private final Map<Long, String> placed = new HashMap<>();
    private int depthLimit;

    private DomeCityRoomsArchive(Room room, String wood, SplittableRandom random) {
        this.room = room;
        this.g = room.g;
        this.building = room.building;
        this.random = random;
        this.wood = wood;
        this.y = room.floorY;
        this.solid = new boolean[room.inside.width()][room.inside.depth()];
        int[] door = building.door();
        this.entry = new int[]{door[0] - building.front.dp, door[1] - building.front.dq};
        this.accent = new String[]{"cyan", "brown", "yellow"}[random.nextInt(3)];
    }

    static void furnish(Room room, int storey, boolean lootHere, String wood, SplittableRandom random) {
        DomeCityRoomsArchive a = new DomeCityRoomsArchive(room, wood, random);
        boolean ground = storey == 0;
        if (lootHere) {
            boolean[][] before = new boolean[room.taken.length][];
            for (int i = 0; i < before.length; i++) {
                before[i] = room.taken[i].clone();
            }
            room.alongWalls(List.of(Item.chest()), random);
            a.markNew(before);
        }
        boolean big = Math.min(room.inside.width(), room.inside.depth()) >= 5;
        boolean tiny = Math.min(room.inside.width(), room.inside.depth()) <= 3;
        if (!tiny || ground) {
            a.catalogue();
        }
        a.readingTables(ground && big ? 2 : ground || !tiny ? 1 : 0, true);
        if (big) {
            a.mapCabinet();
        }
        if (ground && !tiny) {
            a.restorationBench(big);
        }
        a.stacks();
        a.ladderAndCollapse();
        a.gapFill();
        a.rugs();
        a.floorClutter();
        a.ambience();
    }

    // ---- the grid -------------------------------------------------------------------------------------------

    private int depthOf(int p, int q) {
        int[] door = building.door();
        return (door[0] - p) * building.front.dp + (door[1] - q) * building.front.dq;
    }

    private boolean isSolid(int p, int q) {
        return room.inside.contains(p, q) && solid[p - room.inside.p0()][q - room.inside.q0()];
    }

    private boolean ok(int p, int q) {
        return room.free(p, q) && !isSolid(p, q);
    }

    private boolean empty(int p, int h, int q) {
        return "minecraft:air".equals(get(p, y + h, q));
    }

    /**
     * The chest the loot logic put against a wall blocks the floor like anything else: mark what it took, and record
     * it as placed, or the rugs and the clutter, which only see what this room put down, would lay over it.
     */
    private void markNew(boolean[][] before) {
        for (int i = 0; i < solid.length; i++) {
            for (int j = 0; j < solid[i].length; j++) {
                if (room.taken[i][j] && !before[i][j]) {
                    solid[i][j] = true;
                    placed.put(key(room.inside.p0() + i, y + 1, room.inside.q0() + j), "minecraft:chest");
                }
            }
        }
    }

    /** Whether every cell still open can be walked to from the door. */
    private boolean connected() {
        Room r = room;
        int w = r.inside.width();
        int d = r.inside.depth();
        int total = 0;
        for (int i = 0; i < w; i++) {
            for (int j = 0; j < d; j++) {
                if (!solid[i][j]) {
                    total++;
                }
            }
        }
        if (!r.inside.contains(entry[0], entry[1]) || isSolid(entry[0], entry[1])) {
            return false;
        }
        boolean[][] seen = new boolean[w][d];
        ArrayDeque<int[]> queue = new ArrayDeque<>();
        queue.add(new int[]{entry[0] - r.inside.p0(), entry[1] - r.inside.q0()});
        seen[entry[0] - r.inside.p0()][entry[1] - r.inside.q0()] = true;
        int reached = 0;
        while (!queue.isEmpty()) {
            int[] c = queue.poll();
            reached++;
            for (Dir dir : Dir.values()) {
                int i = c[0] + dir.dp;
                int j = c[1] + dir.dq;
                if (i >= 0 && j >= 0 && i < w && j < d && !solid[i][j] && !seen[i][j]) {
                    seen[i][j] = true;
                    queue.add(new int[]{i, j});
                }
            }
        }
        return reached == total;
    }

    /** Takes cells for solid furniture, all or none, only if the room stays walkable. */
    private boolean claim(int[]... cells) {
        for (int[] c : cells) {
            if (!ok(c[0], c[1])) {
                return false;
            }
        }
        for (int[] c : cells) {
            solid[c[0] - room.inside.p0()][c[1] - room.inside.q0()] = true;
        }
        if (!connected()) {
            for (int[] c : cells) {
                solid[c[0] - room.inside.p0()][c[1] - room.inside.q0()] = false;
            }
            return false;
        }
        for (int[] c : cells) {
            room.take(c[0], c[1]);
        }
        return true;
    }

    private void release(List<int[]> cells) {
        for (int[] c : cells) {
            solid[c[0] - room.inside.p0()][c[1] - room.inside.q0()] = false;
            room.taken[c[0] - room.inside.p0()][c[1] - room.inside.q0()] = false;
        }
    }

    /** The way into the room from a wall cell, or null where the cell is not against a wall. */
    private Dir awayFrom(int p, int q) {
        if (p == room.inside.p0()) {
            return Dir.OUT;
        } else if (p == room.inside.p1()) {
            return Dir.IN;
        } else if (q == room.inside.q0()) {
            return Dir.SIDE;
        } else if (q == room.inside.q1()) {
            return Dir.BACK;
        }
        return null;
    }

    /** Whether a wall cell can take furniture: free and off the door and ladder. Shelves may stand before windows. */
    private boolean wallSpot(int p, int q) {
        Dir away = awayFrom(p, q);
        if (away == null || !ok(p, q)) {
            return false;
        }
        int wp = p - away.dp;
        int wq = q - away.dq;
        int[] door = building.door();
        int[] ladder = building.ladder();
        boolean byDoor = Math.abs(wp - door[0]) + Math.abs(wq - door[1]) <= 1;
        boolean byLadder = Math.abs(p - ladder[0]) + Math.abs(q - ladder[1]) <= 1;
        if (building.quarter == DomeCity.Quarter.CIVIC) {
            int[] back = building.backDoor();
            byDoor |= Math.abs(wp - back[0]) + Math.abs(wq - back[1]) <= 1;
        }
        return !byDoor && !byLadder;
    }

    /** A run of wall cells along one wall, or null. */
    private List<int[]> wallRun(int length) {
        for (int[] seed : room.wallCells(random)) {
            Dir away = Dir.values()[seed[2]];
            Dir along = away.clockwise();
            List<int[]> run = new ArrayList<>();
            for (int i = 0; i < length; i++) {
                int p = seed[0] + along.dp * i;
                int q = seed[1] + along.dq * i;
                if (!wallSpot(p, q) || awayFrom(p, q) != away) {
                    break;
                }
                run.add(new int[]{p, q});
            }
            if (run.size() == length) {
                return run;
            }
        }
        return null;
    }

    /** Whether the wall behind a cell is solid on every storey: a window may be broken, so nothing hangs on it. */
    private boolean solidBehind(int[] cell) {
        Dir away = awayOf(cell);
        return !building.isWindow(cell[0] - away.dp, cell[1] - away.dq);
    }

    private Dir awayOf(int[] cell) {
        return awayFrom(cell[0], cell[1]);
    }

    private String face(Dir dir) {
        return g.face(dir);
    }

    private void put(int[] cell, int h, String state) {
        set(cell[0], y + h, cell[1], state);
    }

    private void set(int p, int absY, int q, String state) {
        g.put(p, absY, q, state);
        placed.put(key(p, absY, q), state);
    }

    /** What this room put at a block: the draw may be a single chunk, so the canvas is never read back. */
    private String get(int p, int absY, int q) {
        return placed.getOrDefault(key(p, absY, q), "minecraft:air");
    }

    private static long key(int p, int absY, int q) {
        return (p * 4096L + q) * 4096L + absY;
    }

    private static String pick(SplittableRandom random, String... options) {
        return options[random.nextInt(options.length)];
    }

    // ---- wall pieces ----------------------------------------------------------------------------------------

    /** Three cells of drawers under a sign, a lantern and a clock: the card catalogue. */
    private void catalogue() {
        List<int[]> run = wallRun(3);
        if (run == null || !claim(run.toArray(new int[0][]))) {
            return;
        }
        Dir away = awayOf(run.get(0));
        String f = face(away);
        for (int[] cell : run) {
            put(cell, 1, "handcrafted:" + wood + "_drawer[facing=" + f + ",shape=single,type=1]");
            put(cell, 2, "handcrafted:" + wood + "_drawer[facing=" + f + ",shape=single,type=2]");
        }
        int[] left = run.get(0);
        if (solidBehind(left)) {
            put(left, 3, "minecraft:spruce_wall_sign[facing=" + f + ",waterlogged=false]");
        } else {
            put(left, 3, "minecraft:spruce_sign[rotation=" + DomeCityProps.rotation(g, away) + "]");
        }
        g.extra(left[0], y + 3, left[1], Extra.sign("CARD INDEX", "A - K", "", "ask at the desk"));
        int[] mid = run.get(1);
        put(mid, 3, solidBehind(mid) ? "mcwlights:wall_lantern[facing=" + f + "]" : "mcwlights:tavern_lantern[hanging=false]");
        light(mid[0] + away.dp, 3, mid[1] + away.dq, LIGHT);
        int[] right = run.get(2);
        put(right, 3, solidBehind(right) ? "cluttered:darkwood_clock[facing=" + f + ",waterlogged=false]"
                : "cluttered:filing_box[facing=" + f + ",waterlogged=false]");
    }

    /** Two drawers of maps with a rolled chart on top, a globe, and a chart on the wall over them. */
    private void mapCabinet() {
        List<int[]> run = wallRun(2);
        if (run == null || !claim(run.toArray(new int[0][]))) {
            return;
        }
        String f = face(awayOf(run.get(0)));
        int[] first = run.get(0);
        int[] second = run.get(1);
        put(first, 1, "another_furniture:" + wood + "_drawer[facing=" + f + ",open=false]");
        put(second, 1, "another_furniture:" + wood + "_drawer[facing=" + f + ",open=false]");
        put(first, 2, "dustydecorations:vintage_globe[facing=" + f + ",waterlogged=false]");
        put(second, 2, "dustydecorations:treasure_map[face=floor,facing=" + f + "]");
        put(first, 3, solidBehind(first) ? "cluttered:antique_map[face=wall,facing=" + f + "]"
                : "cluttered:stack_of_books_tall[facing=" + f + ",waterlogged=false]");
    }

    /** A bench of jars, a candle and a map table: where torn pages were mended. */
    private void restorationBench(boolean big) {
        List<int[]> run = wallRun(big ? 4 : 2);
        if (run == null || !claim(run.toArray(new int[0][]))) {
            run = wallRun(big ? 3 : 2);
            if (run == null || !claim(run.toArray(new int[0][]))) {
                return;
            }
        }
        Dir away = awayOf(run.get(0));
        String f = face(away);
        String counter = "handcrafted:" + wood + "_counter[facing=" + f + ",counter=smooth_stone,type=1]";
        String[] tops = {"cluttered:small_glass_jars[facing=" + f + ",waterlogged=false]",
                "mcwlights:golden_low_candle_holder", null,
                "cluttered:brass_key[facing=" + f + ",waterlogged=false]"};
        for (int i = 0; i < run.size(); i++) {
            int[] cell = run.get(i);
            if (i == 2 && run.size() >= 3) {
                put(cell, 1, "minecraft:cartography_table");
                continue;
            }
            put(cell, 1, counter);
            put(cell, 2, tops[i]);
            if (i == 1) {
                light(cell[0], 3, cell[1], LIGHT);
            }
        }
        int[] last = run.get(run.size() - 1);
        if (solidBehind(last)) {
            put(last, 3, "mcwlights:tavern_wall_lantern[facing=" + f + "]");
        }
    }

    // ---- the reading tables ---------------------------------------------------------------------------------

    private void readingTables(int count, boolean twinAllowed) {
        int placed = 0;
        List<int[]> cells = new ArrayList<>();
        int front = 2;
        for (int p = room.inside.p0(); p <= room.inside.p1(); p++) {
            for (int q = room.inside.q0(); q <= room.inside.q1(); q++) {
                boolean ring = awayFrom(p, q) != null;
                cells.add(new int[]{p, q, ring ? 1 : 0});
            }
        }
        int maxDepth = 0;
        for (int[] c : cells) {
            maxDepth = Math.max(maxDepth, depthOf(c[0], c[1]));
        }
        depthLimit = Math.max(front, (int) Math.round(maxDepth * 0.45));
        for (int i = cells.size() - 1; i > 0; i--) {
            int j = random.nextInt(i + 1);
            int[] t = cells.get(i);
            cells.set(i, cells.get(j));
            cells.set(j, t);
        }
        // Interior cells in the front part of the room first, then any interior cell, then the walls.
        cells.sort((a, b) -> Integer.compare(score(a), score(b)));
        for (int minChairs = 2; minChairs >= 1; minChairs--) {
            for (int[] c : cells) {
                if (placed >= count) {
                    break;
                }
                if (tableNear(c[0], c[1]) || !ok(c[0], c[1])) {
                    continue;
                }
                if (readingTable(c[0], c[1], twinAllowed, minChairs)) {
                    placed++;
                }
            }
        }
    }

    private int score(int[] c) {
        boolean frontPart = depthOf(c[0], c[1]) <= depthLimit && depthOf(c[0], c[1]) >= 2;
        return c[2] * 2 + (frontPart ? 0 : 1);
    }

    private boolean tableNear(int p, int q) {
        for (int[] t : tableCells) {
            if (Math.max(Math.abs(t[0] - p), Math.abs(t[1] - q)) < 3) {
                return true;
            }
        }
        return false;
    }

    private boolean readingTable(int p, int q, boolean twinAllowed, int minChairs) {
        Dir axis = random.nextBoolean() ? Dir.OUT : Dir.SIDE;
        Dir across = axis.clockwise();
        for (int attempt = 0; attempt < 2; attempt++) {
            boolean twin = attempt == 0 && (twinAllowed || Math.min(room.inside.width(), room.inside.depth()) >= 5);
            List<int[]> tables = new ArrayList<>();
            tables.add(new int[]{p, q});
            if (twin) {
                tables.add(new int[]{p + axis.dp, q + axis.dq});
            }
            List<int[]> chairs = new ArrayList<>();
            List<Dir> chairSides = new ArrayList<>();
            for (int[] t : tables) {
                for (Dir side : new Dir[]{across, across.opposite(), axis, axis.opposite()}) {
                    boolean end = side == axis || side == axis.opposite();
                    if (end && (tables.size() > 1 && (side == axis) == (t == tables.get(0)))) {
                        continue;
                    }
                    int cp = t[0] + side.dp;
                    int cq = t[1] + side.dq;
                    if (ok(cp, cq)) {
                        chairs.add(new int[]{cp, cq});
                        chairSides.add(side);
                    }
                }
            }
            if (!claim(tables.toArray(new int[0][]))) {
                continue;
            }
            List<int[]> picked = new ArrayList<>();
            List<Dir> pickedSides = new ArrayList<>();
            for (int i = 0; i < chairs.size() && picked.size() < (twin ? 3 : 2); i++) {
                if (claim(chairs.get(i))) {
                    picked.add(chairs.get(i));
                    pickedSides.add(chairSides.get(i));
                }
            }
            if (picked.size() < minChairs) {
                release(tables);
                release(picked);
                continue;
            }
            chairs = picked;
            chairSides = pickedSides;
            for (int[] t : tables) {
                put(t, 1, "handcrafted:" + wood + "_table[color=none,shape=single]");
                tableCells.add(t);
            }
            for (int i = 0; i < chairs.size(); i++) {
                String facing = face(chairSides.get(i).opposite());
                if (i == chairs.size() - 1 && chairs.size() > 1 && random.nextInt(3) == 0) {
                    facing = face(chairSides.get(i));
                }
                String chair = i == 0 && random.nextInt(2) == 0
                        ? "interiors:brown_chair[armrests=both,cropped_back=false,facing=" + facing + "]"
                        : "handcrafted:" + wood + "_chair[facing=" + facing + ",color=none]";
                put(chairs.get(i), 1, chair);
            }
            dressTable(tables);
            return true;
        }
        return false;
    }

    private void dressTable(List<int[]> tables) {
        int[] first = tables.get(0);
        String f = face(random.nextBoolean() ? Dir.OUT : Dir.SIDE);
        put(first, 2, "cluttered:steampunk_lamp[facing=" + f + ",waterlogged=false]");
        light(first[0], 3, first[1], LIGHT);
        put(first, 4, "mcwlights:tavern_lantern[hanging=true]");
        if (tables.size() > 1) {
            int[] second = tables.get(1);
            String top = pick(random, "cluttered:book_open[facing=" + f + ",waterlogged=false]",
                    "dustydecorations:books[facing=" + f + ",texture=" + random.nextInt(3) + ",waterlogged=false]",
                    "cluttered:stack_of_books[facing=" + f + ",waterlogged=false]");
            put(second, 2, top);
            if (random.nextBoolean()) {
                set(second[0], y + 2, second[1], "cluttered:brass_key[facing=" + f + ",waterlogged=false]");
            }
        }
    }

    // ---- the stacks -----------------------------------------------------------------------------------------

    private String shelfBlock() {
        int roll = random.nextInt(20);
        if (roll < 13) {
            return "minecraft:bookshelf";
        } else if (roll < 16) {
            return "cluttered:sycamore_bookshelf";
        } else if (roll < 19) {
            return "cluttered:poplar_bookshelf";
        }
        return "cluttered:willow_bookshelf_bottles";
    }

    private void stack(int p, int q, int height) {
        for (int h = 1; h <= height; h++) {
            set(p, y + h, q, shelfBlock());
        }
        if (height < 3 && random.nextBoolean()) {
            set(p, y + height + 1, q, "dustydecorations:books[facing=" + face(Dir.values()[random.nextInt(4)])
                    + ",texture=" + random.nextInt(3) + ",waterlogged=false]");
        }
    }

    private int heightOf() {
        int roll = random.nextInt(10);
        return roll < 7 ? 3 : roll < 9 ? 2 : 1;
    }

    /** Rows of shelves across the back of the room with a gap to cross at, and the stacks round the walls. */
    private void stacks() {
        int maxDepth = 0;
        for (int p = room.inside.p0(); p <= room.inside.p1(); p++) {
            for (int q = room.inside.q0(); q <= room.inside.q1(); q++) {
                maxDepth = Math.max(maxDepth, depthOf(p, q));
            }
        }
        int start = Math.max(depthLimit + 2, 4);
        Dir along = building.front.clockwise();
        boolean alongP = along.dp != 0;
        int gap = 1 + random.nextInt(3);
        for (int d = start; d <= maxDepth - 2; d += 3) {
            for (int p = room.inside.p0(); p <= room.inside.p1(); p++) {
                for (int q = room.inside.q0(); q <= room.inside.q1(); q++) {
                    if (depthOf(p, q) != d || awayFrom(p, q) != null) {
                        continue;
                    }
                    int index = alongP ? p - room.inside.p0() : q - room.inside.q0();
                    if ((index + gap) % 4 == 0) {
                        continue;
                    }
                    if (claim(new int[]{p, q})) {
                        stack(p, q, heightOf());
                    }
                }
            }
        }
        for (int[] cell : room.wallCells(random)) {
            if (random.nextInt(6) == 0 || !wallSpot(cell[0], cell[1])) {
                continue;
            }
            if (claim(new int[]{cell[0], cell[1]})) {
                stack(cell[0], cell[1], random.nextInt(4) == 0 ? 2 : 3);
            }
        }
    }

    /** A library ladder against a tall stack, and a shelf that has come down with its books on the floor. */
    private void ladderAndCollapse() {
        boolean laddered = false;
        boolean collapsed = false;
        for (int[] cell : room.wallCells(random)) {
            Dir away = Dir.values()[cell[2]];
            if (!isSolid(cell[0], cell[1]) || awayFrom(cell[0], cell[1]) == null) {
                continue;
            }
            int ip = cell[0] + away.dp;
            int iq = cell[1] + away.dq;
            boolean tall = get(cell[0], y + 3, cell[1]) != null && get(cell[0], y + 3, cell[1]).contains("book");
            if (!room.free(ip, iq) || isSolid(ip, iq) || ip == entry[0] && iq == entry[1]) {
                continue;
            }
            if (!laddered && tall) {
                for (int h = 1; h <= 3; h++) {
                    set(ip, y + h, iq, "minecraft:ladder[facing=" + face(away) + ",waterlogged=false]");
                }
                room.take(ip, iq);
                laddered = true;
            } else if (!collapsed && !tall) {
                set(ip, y + 1, iq, "dustydecorations:book_stack[facing=" + face(away) + ",texture=" + random.nextInt(3) + "]");
                room.take(ip, iq);
                collapsed = true;
            }
            if (laddered && collapsed) {
                return;
            }
        }
        // No stack came down by chance: bring one down, books spilled in the aisle in front of it.
        if (!collapsed) {
            for (int[] cell : room.wallCells(random)) {
                Dir away = Dir.values()[cell[2]];
                int ip = cell[0] + away.dp;
                int iq = cell[1] + away.dq;
                if (isSolid(cell[0], cell[1]) && room.free(ip, iq) && !isSolid(ip, iq)
                        && get(cell[0], y + 2, cell[1]) != null && get(cell[0], y + 2, cell[1]).contains("bookshelf")) {
                    set(cell[0], y + 2, cell[1], "minecraft:air");
                    set(cell[0], y + 3, cell[1], "minecraft:air");
                    set(ip, y + 1, iq, "dustydecorations:book_stack[facing=" + face(away) + ",texture=1]");
                    room.take(ip, iq);
                    return;
                }
            }
        }
    }

    /** What fills a wall cell with no stack: a barrel of old files, a plant, a low drawer with jars. */
    private void gapFill() {
        for (int[] cell : room.wallCells(random)) {
            if (!wallSpot(cell[0], cell[1]) || random.nextInt(3) == 0) {
                continue;
            }
            Dir away = Dir.values()[cell[2]];
            String f = face(away);
            switch (random.nextInt(3)) {
                case 0 -> {
                    if (claim(new int[]{cell[0], cell[1]})) {
                        put(cell, 1, "minecraft:barrel[facing=up,open=false]");
                        put(cell, 2, "cluttered:paper_pile[facing=" + f + ",waterlogged=false]");
                    }
                }
                case 1 -> {
                    if (claim(new int[]{cell[0], cell[1]})) {
                        put(cell, 1, "another_furniture:" + wood + "_drawer[facing=" + f + ",open=false]");
                        put(cell, 2, "dustydecorations:jars[amount=" + (1 + random.nextInt(4)) + ",facing=" + f + ",waterlogged=false]");
                    }
                }
                default -> {
                    if (claim(new int[]{cell[0], cell[1]})) {
                        put(cell, 1, "minecraft:potted_fern");
                    }
                }
            }
        }
    }

    // ---- warmth and dust ------------------------------------------------------------------------------------

    private void light(int p, int h, int q, String state) {
        if (room.inside.contains(p, q) && empty(p, h, q)) {
            set(p, y + h, q, state);
        }
    }

    /** A rug under each table and a runner of the room's colour from the door. */
    private void rugs() {
        String base = random.nextBoolean() ? "minecraft:gray_carpet" : "minecraft:light_gray_carpet";
        for (int[] t : tableCells) {
            for (int p = t[0] - 1; p <= t[0] + 1; p++) {
                for (int q = t[1] - 1; q <= t[1] + 1; q++) {
                    if (room.inside.contains(p, q) && empty(p, 1, q) && random.nextInt(8) > 0) {
                        set(p, y + 1, q, base);
                    }
                }
            }
        }
        for (int step = 1; step <= 3; step++) {
            int p = entry[0] - building.front.dp * (step - 1);
            int q = entry[1] - building.front.dq * (step - 1);
            if (room.inside.contains(p, q) && empty(p, 1, q)) {
                set(p, y + 1, q, "minecraft:" + accent + "_carpet");
            }
        }
    }

    /** Papers and books left on the floor, and moss where the damp got in. */
    private void floorClutter() {
        int placed = 0;
        for (int[] cell : room.wallCells(random)) {
            if (placed >= 4) {
                break;
            }
            int ip = cell[0] + Dir.values()[cell[2]].dp;
            int iq = cell[1] + Dir.values()[cell[2]].dq;
            if (ok(ip, iq) && empty(ip, 1, iq)) {
                String f = face(Dir.values()[random.nextInt(4)]);
                set(ip, y + 1, iq, random.nextInt(4) == 0 ? "minecraft:moss_carpet"
                        : "dustydecorations:scattered_papers[facing=" + f + ",texture=" + random.nextInt(4) + "]");
                room.take(ip, iq);
                placed++;
            }
        }
    }

    /** A few dim pools, one candle up on a stack, and cobwebs where nobody reached. */
    private void ambience() {
        int ceiling = y + DomeCity.STOREY - 1;
        int[] ladder = building.ladder();
        light(ladder[0] + building.front.dp, 3, ladder[1] + building.front.dq, DIM_LIGHT);
        light(entry[0] - building.front.dp, 3, entry[1] - building.front.dq, DIM_LIGHT);
        for (int[] cell : room.wallCells(random)) {
            if (isSolid(cell[0], cell[1]) && !empty(cell[0], 3, cell[1]) && empty(cell[0], 4, cell[1])
                    && get(cell[0], y + 3, cell[1]).contains("book")) {
                set(cell[0], y + 4, cell[1], "mcwlights:golden_low_candle_holder");
                light(cell[0] + Dir.values()[cell[2]].dp, 3, cell[1] + Dir.values()[cell[2]].dq, DIM_LIGHT);
                break;
            }
        }
        int[][] corners = {{room.inside.p0(), room.inside.q0()}, {room.inside.p0(), room.inside.q1()},
                {room.inside.p1(), room.inside.q0()}, {room.inside.p1(), room.inside.q1()}};
        for (int[] corner : corners) {
            if (random.nextInt(2) == 0 && !(corner[0] == ladder[0] && corner[1] == ladder[1])
                    && "minecraft:air".equals(get(corner[0], ceiling, corner[1]))) {
                set(corner[0], ceiling, corner[1], "minecraft:cobweb");
            }
        }
    }
}
