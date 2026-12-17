package dev.nc1107.packpack;

import dev.nc1107.packpack.DomeCity.Dir;
import dev.nc1107.packpack.DomeCity.Extra;
import dev.nc1107.packpack.DomeCity.Painter;
import dev.nc1107.packpack.DomeCity.Rect;
import dev.nc1107.packpack.DomeCityBuildings.Building;
import dev.nc1107.packpack.DomeCityBuildings.Kind;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Set;
import java.util.SplittableRandom;

/**
 * What is inside the first dome's buildings: furniture from the pack's furniture mods set against the walls the way
 * people leave a room, a table in the middle where there is room, a lantern under the ceiling, the odd cobweb, and the
 * city's loot in the chests the story places.
 */
final class DomeCityRooms {

    static final String ROOM_LIGHT = "minecraft:light[level=11]";

    private DomeCityRooms() {
    }

    /**
     * A thing set against a wall: its block (with {F} for the way it faces into the room), whether it is a bed, and
     * what stands on top of it, if anything.
     */
    record Item(String state, boolean bed, Extra extra, String top) {
        static Item of(String state) {
            return new Item(state, false, null, null);
        }

        static Item on(String state, String top) {
            return new Item(state, false, null, top);
        }

        static Item bed(String colour) {
            return new Item("minecraft:" + colour + "_bed", true, null, null);
        }

        static Item chest() {
            return new Item("minecraft:chest[facing={F},type=single]", false, Extra.loot(DomeCity.CITY_LOOT), null);
        }
    }

    /** One storey's room: its inside, what is taken, and the way in. */
    static final class Room {
        final Building building;
        final Painter g;
        final int floorY;
        final Rect inside;
        final boolean[][] taken;
        final Set<Long> topped = new HashSet<>();

        Room(Building building, Painter g, int storey) {
            this.building = building;
            this.g = g;
            floorY = building.plan.street + storey * DomeCity.STOREY;
            Rect r = building.rect;
            inside = new Rect(r.p0() + 1, r.p1() - 1, r.q0() + 1, r.q1() - 1);
            taken = new boolean[inside.width()][inside.depth()];
            int[] ladder = building.ladder();
            take(ladder[0], ladder[1]);
            take(ladder[0] + building.front.dp, ladder[1] + building.front.dq);
            // The cells inside each door, and a way from the door to the middle and to the ladder.
            int[] door = building.door();
            for (int step = 1; step <= 3; step++) {
                take(door[0] - building.front.dp * step, door[1] - building.front.dq * step);
            }
            if (building.quarter == DomeCity.Quarter.CIVIC) {
                int[] back = building.backDoor();
                for (int step = 1; step <= 2; step++) {
                    take(back[0] + building.front.dp * step, back[1] + building.front.dq * step);
                }
            }
        }

        boolean free(int p, int q) {
            return inside.contains(p, q) && !taken[p - inside.p0()][q - inside.q0()];
        }

        void take(int p, int q) {
            if (inside.contains(p, q)) {
                taken[p - inside.p0()][q - inside.q0()] = true;
            }
        }

        /** The cells along the walls, each with the way into the room from its wall, in a shuffled order. */
        List<int[]> wallCells(SplittableRandom random) {
            List<int[]> cells = new ArrayList<>();
            for (int p = inside.p0(); p <= inside.p1(); p++) {
                for (int q = inside.q0(); q <= inside.q1(); q++) {
                    Dir away = null;
                    if (p == inside.p0()) {
                        away = Dir.OUT;
                    } else if (p == inside.p1()) {
                        away = Dir.IN;
                    } else if (q == inside.q0()) {
                        away = Dir.SIDE;
                    } else if (q == inside.q1()) {
                        away = Dir.BACK;
                    }
                    if (away != null) {
                        cells.add(new int[]{p, q, away.ordinal()});
                    }
                }
            }
            for (int i = cells.size() - 1; i > 0; i--) {
                int j = random.nextInt(i + 1);
                int[] t = cells.get(i);
                cells.set(i, cells.get(j));
                cells.set(j, t);
            }
            return cells;
        }

        /** Sets items against the walls, one per free cell, a bed taking a second cell into the room. */
        void alongWalls(List<Item> items, SplittableRandom random) {
            List<int[]> cells = wallCells(random);
            int next = 0;
            for (Item item : items) {
                while (next < cells.size()) {
                    int[] cell = cells.get(next++);
                    Dir away = Dir.values()[cell[2]];
                    if (!free(cell[0], cell[1])) {
                        continue;
                    }
                    if (item.bed()) {
                        int fp = cell[0] + away.dp;
                        int fq = cell[1] + away.dq;
                        if (!free(fp, fq)) {
                            continue;
                        }
                        String facing = g.face(away.opposite());
                        g.put(cell[0], floorY + 1, cell[1], item.state() + "[facing=" + facing + ",part=head,occupied=false]");
                        g.put(fp, floorY + 1, fq, item.state() + "[facing=" + facing + ",part=foot,occupied=false]");
                        take(cell[0], cell[1]);
                        take(fp, fq);
                        // The cells beside the foot of a bed stay clear, so it can be walked round.
                        take(fp + away.dp, fq + away.dq);
                        break;
                    }
                    g.put(cell[0], floorY + 1, cell[1], item.state().replace("{F}", g.face(away)).replace("{A}", g.face(away.opposite())));
                    if (item.top() != null) {
                        g.put(cell[0], floorY + 2, cell[1], item.top().replace("{F}", g.face(away)));
                        topped.add(cell[0] * 4096L + cell[1]);
                    }
                    if (item.extra() != null) {
                        g.extra(cell[0], floorY + 1, cell[1], item.extra());
                    }
                    take(cell[0], cell[1]);
                    break;
                }
            }
        }

        /**
         * Things hung on the walls at eye height (boards, shelves), facing into the room: never on a window, a door, the
         * ladder or over something that has a thing standing on it.
         */
        void onWalls(List<String> states, SplittableRandom random) {
            int[] ladder = building.ladder();
            int[] door = building.door();
            int[] back = building.backDoor();
            boolean backDoor = building.quarter == DomeCity.Quarter.CIVIC;
            int next = 0;
            List<int[]> cells = wallCells(random);
            for (String state : states) {
                while (next < cells.size()) {
                    int[] cell = cells.get(next++);
                    Dir away = Dir.values()[cell[2]];
                    int wp = cell[0] - away.dp;
                    int wq = cell[1] - away.dq;
                    boolean byDoor = Math.abs(wp - door[0]) + Math.abs(wq - door[1]) <= 1
                            || backDoor && Math.abs(wp - back[0]) + Math.abs(wq - back[1]) <= 1;
                    boolean byLadder = Math.abs(cell[0] - ladder[0]) + Math.abs(cell[1] - ladder[1]) <= 1;
                    if (byDoor || byLadder || building.isWindow(wp, wq) || topped.contains(cell[0] * 4096L + cell[1])) {
                        continue;
                    }
                    g.put(cell[0], floorY + 2, cell[1], state.replace("{F}", g.face(away)));
                    topped.add(cell[0] * 4096L + cell[1]);
                    break;
                }
            }
        }

        /** A table in the middle with chairs round it, where the room is wide enough to walk past it. */
        void table(String table, String chair) {
            if (inside.width() < 5 || inside.depth() < 5) {
                return;
            }
            int p = (inside.p0() + inside.p1()) / 2;
            int q = (inside.q0() + inside.q1()) / 2;
            if (!free(p, q)) {
                q += 1;
            }
            if (!free(p, q)) {
                return;
            }
            g.put(p, floorY + 1, q, table);
            take(p, q);
            for (Dir dir : Dir.values()) {
                int cp = p + dir.dp;
                int cq = q + dir.dq;
                if (free(cp, cq) && (dir == Dir.SIDE || dir == Dir.BACK)) {
                    g.put(cp, floorY + 1, cq, chair.replace("{F}", g.face(dir.opposite())));
                    take(cp, cq);
                }
            }
        }

        /** A lantern hanging in the middle, invisible light over the rest, and a cobweb or two in the corners. */
        void lights(SplittableRandom random, boolean lantern) {
            int ceiling = floorY + DomeCity.STOREY - 1;
            int mp = (inside.p0() + inside.p1()) / 2;
            int mq = (inside.q0() + inside.q1()) / 2;
            if (lantern) {
                g.put(mp, ceiling, mq, "minecraft:lantern[hanging=true]");
            }
            for (int p = inside.p0() + 1; p <= inside.p1(); p += 4) {
                for (int q = inside.q0() + 1; q <= inside.q1(); q += 4) {
                    if (p != mp || q != mq) {
                        g.put(p, floorY + 3, q, ROOM_LIGHT);
                    }
                }
            }
            int[][] corners = {{inside.p0(), inside.q0()}, {inside.p0(), inside.q1()}, {inside.p1(), inside.q0()}, {inside.p1(), inside.q1()}};
            int[] ladder = building.ladder();
            for (int[] corner : corners) {
                if (random.nextInt(4) == 0 && !(corner[0] == ladder[0] && corner[1] == ladder[1])) {
                    g.put(corner[0], ceiling, corner[1], "minecraft:cobweb");
                }
            }
        }

        /** Carpet over some of the free floor, worn through in places. */
        void rug(String carpet, SplittableRandom random) {
            int mp = (inside.p0() + inside.p1()) / 2;
            int mq = (inside.q0() + inside.q1()) / 2;
            for (int p = mp - 1; p <= mp + 1; p++) {
                for (int q = mq - 2; q <= mq + 2; q++) {
                    if (free(p, q) && random.nextInt(6) > 0) {
                        g.put(p, floorY + 1, q, carpet);
                    }
                }
            }
        }
    }

    static void furnish(Building b, Painter g, int storey, SplittableRandom random) {
        Room room = new Room(b, g, storey);
        boolean ground = storey == 0;
        boolean lootHere = b.loot && storey == b.floors - 1;
        List<Item> items = new ArrayList<>();
        String wood = b.quarter == DomeCity.Quarter.CIVIC ? "dark_oak" : random.nextBoolean() ? "spruce" : "oak";
        switch (b.kind) {
            case HOME -> {
                String[] colours = {"red", "blue", "green", "brown", "cyan", "light_gray"};
                String colour = colours[random.nextInt(colours.length)];
                if (lootHere) {
                    items.add(Item.chest());
                }
                if (!ground || b.floors == 1) {
                    items.add(Item.bed(colour));
                    items.add(Item.of("handcrafted:" + wood + "_nightstand[facing={F},color=none]"));
                    items.add(Item.of("handcrafted:" + wood + "_cupboard[facing={F},type=1]"));
                    if (room.inside.width() > 5 && room.inside.depth() > 5) {
                        items.add(Item.bed(colour));
                    }
                }
                if (ground || b.floors == 1) {
                    items.add(Item.of("handcrafted:" + wood + "_couch[facing={F},color=" + colour + ",shape=single]"));
                    items.add(Item.of("handcrafted:" + wood + "_counter[facing={F},counter=" + wood + "_planks,type=1]"));
                    items.add(Item.of("minecraft:furnace[facing={F},lit=false]"));
                    items.add(Item.of("handcrafted:" + wood + "_shelf[facing={F},shape=single,type=1]"));
                }
                items.add(Item.of("minecraft:barrel[facing=up,open=false]"));
                items.add(Item.of("minecraft:potted_fern"));
                room.alongWalls(items, random);
                room.table("handcrafted:" + wood + "_table[color=none,shape=single]", "handcrafted:" + wood + "_chair[facing={F},color=none]");
                room.rug("minecraft:" + (colour.equals("light_gray") ? "gray" : colour) + "_carpet", random);
                room.lights(random, true);
            }
            case OFFICE, CLINIC, ARCHIVE -> {
                if (lootHere) {
                    items.add(Item.chest());
                }
                if (b.kind == Kind.CLINIC) {
                    items.add(Item.bed("white"));
                    items.add(Item.bed("white"));
                    items.add(Item.of("minecraft:brewing_stand"));
                    items.add(Item.of("handcrafted:birch_cupboard[facing={F},type=1]"));
                    items.add(Item.of("minecraft:cauldron"));
                    items.add(Item.bed("white"));
                } else if (b.kind == Kind.ARCHIVE) {
                    for (int i = 0; i < 6; i++) {
                        items.add(Item.of("minecraft:bookshelf"));
                    }
                    items.add(Item.of("minecraft:lectern[facing={F},has_book=false,powered=false]"));
                    items.add(Item.of("handcrafted:" + wood + "_drawer[facing={F},shape=single,type=1]"));
                    items.add(Item.of("minecraft:bookshelf"));
                    items.add(Item.of("minecraft:bookshelf"));
                } else {
                    items.add(Item.of("handcrafted:" + wood + "_desk[facing={A},color=none]"));
                    items.add(Item.of("handcrafted:" + wood + "_desk[facing={A},color=none]"));
                    items.add(Item.of("handcrafted:" + wood + "_drawer[facing={F},shape=single,type=2]"));
                    items.add(Item.of("minecraft:bookshelf"));
                    items.add(Item.of("handcrafted:" + wood + "_shelf[facing={F},shape=single,type=2]"));
                    items.add(Item.of("minecraft:cartography_table"));
                    items.add(Item.of("minecraft:potted_azalea_bush"));
                }
                room.alongWalls(items, random);
                if (b.kind == Kind.ARCHIVE) {
                    room.table("handcrafted:" + wood + "_table[color=none,shape=single]", "handcrafted:" + wood + "_chair[facing={F},color=none]");
                } else if (b.kind == Kind.OFFICE) {
                    room.table("handcrafted:" + wood + "_desk[facing=north,color=none]", "handcrafted:" + wood + "_chair[facing={F},color=none]");
                }
                room.lights(random, true);
            }
            case DEPOT -> {
                // The dispatch office of the outpost's stores: a counter with its bell and ledger, the stock on shelves
                // and in sacks and crates along the walls, and the last orders still pinned up.
                if (lootHere) {
                    items.add(Item.chest());
                }
                if (ground) {
                    items.add(Item.on("handcrafted:spruce_counter[facing={F},counter=spruce_planks,type=1]", "another_furniture:service_bell"));
                    items.add(Item.on("handcrafted:spruce_counter[facing={F},counter=spruce_planks,type=1]", "supplementaries:book_pile_horizontal"));
                    items.add(Item.of("another_furniture:gray_tall_stool"));
                }
                items.add(Item.on("minecraft:barrel[facing=up,open=false]", "supplementaries:sack[open=false]"));
                items.add(Item.of("farmersdelight:rice_bag"));
                items.add(Item.on("farmersdelight:spruce_cabinet[facing={F},open=false]", "farmersdelight:wooden_basket[facing=up]"));
                items.add(Item.of("supplementaries:sack[open=false]"));
                items.add(Item.on("minecraft:barrel[facing=up,open=false]", "supplementaries:jar"));
                items.add(Item.of("another_furniture:spruce_drawer[facing={F},open=false]"));
                items.add(Item.of("farmersdelight:rice_bale[facing=up]"));
                items.add(Item.of("supplementaries:sack[open=false]"));
                room.alongWalls(items, random);
                room.onWalls(List.of("supplementaries:notice_board[facing={F},has_book=false]",
                        "another_furniture:spruce_shelf[facing={F},horizontal=single]",
                        "supplementaries:item_shelf[facing={F}]",
                        "another_furniture:spruce_shelf[facing={F},horizontal=single]"), random);
                room.table("another_furniture:spruce_table[facing=north,leg_1=true,leg_2=true,leg_3=true,leg_4=true]", "another_furniture:spruce_chair[facing={F}]");
                room.lights(random, true);
            }
            case WORKSHOP -> {
                // A repair shop for the outpost's pumps and suits: benches with their tools still out, a forge corner, a
                // board of what was being worked on, parts in drawers and jars.
                if (lootHere) {
                    items.add(Item.chest());
                }
                items.add(Item.on("handcrafted:spruce_counter[facing={F},counter=smooth_stone,type=1]", "supplementaries:hourglass[facing=up]"));
                items.add(Item.of("another_furniture:gray_tall_stool"));
                items.add(Item.on("handcrafted:spruce_counter[facing={F},counter=smooth_stone,type=1]", "supplementaries:jar"));
                items.add(Item.of("minecraft:chipped_anvil[facing={F}]"));
                items.add(Item.of("minecraft:grindstone[face=floor,facing={F}]"));
                items.add(Item.of("handcrafted:spruce_drawer[facing={F},shape=single,type=2]"));
                if (ground) {
                    items.add(Item.of("minecraft:blast_furnace[facing={F},lit=false]"));
                    items.add(Item.on("minecraft:smithing_table", "supplementaries:jar"));
                }
                items.add(Item.of("supplementaries:sack[open=false]"));
                items.add(Item.of("another_furniture:spruce_drawer[facing={F},open=false]"));
                room.alongWalls(items, random);
                room.onWalls(List.of("supplementaries:blackboard[facing={F}]",
                        "supplementaries:item_shelf[facing={F}]",
                        "handcrafted:spruce_shelf[facing={F},shape=single,type=3]",
                        "supplementaries:item_shelf[facing={F}]"), random);
                room.table("handcrafted:spruce_table[color=none,shape=single]", "another_furniture:gray_tall_stool");
                room.lights(random, true);
            }
            case PUMPHOUSE -> {
                if (ground) {
                    pumps(room);
                }
                items.add(Item.of("minecraft:barrel[facing=up,open=false]"));
                items.add(Item.of("minecraft:lever[face=floor,facing={F},powered=false]"));
                room.alongWalls(items, random);
                room.lights(random, true);
            }
            default -> room.lights(random, true);
        }
    }

    /** Two copper tanks with a bar ring and a chain pipe to the ceiling, where there is room for them. */
    private static void pumps(Room room) {
        Rect in = room.inside;
        if (in.width() < 5 || in.depth() < 5) {
            return;
        }
        int mq = (in.q0() + in.q1()) / 2;
        for (int p = in.p0() + 1; p + 1 <= in.p1() - 1; p += 4) {
            for (int dp = 0; dp <= 1; dp++) {
                for (int dq = 0; dq <= 1; dq++) {
                    if (!room.free(p + dp, mq + dq)) {
                        return;
                    }
                }
            }
            for (int dp = 0; dp <= 1; dp++) {
                for (int dq = 0; dq <= 1; dq++) {
                    for (int y = room.floorY + 1; y <= room.floorY + 3; y++) {
                        room.g.put(p + dp, y, mq + dq, y == room.floorY + 2 ? "minecraft:waxed_copper_grate" : "minecraft:oxidized_copper");
                    }
                    room.take(p + dp, mq + dq);
                }
            }
            room.g.put(p, room.floorY + 4, mq, "minecraft:chain[axis=y]");
        }
    }

    /** Open, level, dry paving with a painted border: room for a player's own machines. */
    static void yard(Building b, Painter g) {
        Rect r = b.rect;
        for (int p = r.p0(); p <= r.p1(); p++) {
            for (int q = r.q0(); q <= r.q1(); q++) {
                boolean edge = p == r.p0() || p == r.p1() || q == r.q0() || q == r.q1();
                String block = edge ? ((p + q) % 2 == 0 ? "minecraft:yellow_concrete" : "minecraft:black_concrete") : "minecraft:smooth_stone";
                g.put(p, b.plan.street, q, block);
            }
        }
        // Two crates left at the back corners, and a sign at the front naming the yard.
        int[] door = b.door();
        Dir back = b.front.opposite();
        int bp = door[0] + back.dp * ((b.front == Dir.OUT || b.front == Dir.IN ? r.width() : r.depth()) - 2);
        int bq = door[1] + back.dq * ((b.front == Dir.OUT || b.front == Dir.IN ? r.width() : r.depth()) - 2);
        Dir across = b.front.clockwise();
        int span = (b.front == Dir.OUT || b.front == Dir.IN ? r.depth() : r.width()) / 2 - 1;
        g.put(bp + across.dp * span, b.plan.street + 1, bq + across.dq * span, "minecraft:barrel[facing=up,open=false]");
        g.put(bp - across.dp * span, b.plan.street + 1, bq - across.dq * span, "minecraft:barrel[facing=up,open=false]");
        g.put(bp - across.dp * span, b.plan.street + 2, bq - across.dq * span, "minecraft:barrel[facing=up,open=false]");
        int sp = door[0] - back.dp * 0 + across.dp * (span);
        int sq = door[1] - back.dq * 0 + across.dq * (span);
        g.put(sp, b.plan.street + 1, sq, "minecraft:spruce_sign[rotation=" + DomeCityProps.rotation(g, b.front) + "]");
        g.extra(sp, b.plan.street + 1, sq, DomeCity.Extra.sign("WORKS YARD", "keep clear", "level and dry", "for heavy plant"));
    }

    /** Glass on a birch frame over planted beds with a water channel down the middle, some of it gone to seed. */
    static void greenhouse(Building b, Painter g, SplittableRandom random) {
        Rect r = b.rect;
        int street = b.plan.street;
        int top = street + 5;
        boolean alongP = b.front == Dir.SIDE || b.front == Dir.BACK;
        String[] crops = {"minecraft:wheat[age=7]", "minecraft:carrots[age=7]", "minecraft:potatoes[age=5]", "minecraft:beetroots[age=3]",
                "farmersdelight:cabbages[age=7]", "minecraft:wheat[age=4]"};
        int[] door = b.door();
        for (int p = r.p0(); p <= r.p1(); p++) {
            for (int q = r.q0(); q <= r.q1(); q++) {
                if (!g.columnOnCanvas(p, q)) {
                    continue;
                }
                boolean wall = b.isWall(p, q);
                if (wall) {
                    int along = (p == r.p0() || p == r.p1()) ? q - r.q0() : p - r.p0();
                    boolean frame = b.isCorner(p, q) || along % 4 == 0;
                    g.put(p, street, q, "minecraft:stone_bricks");
                    g.put(p, street + 1, q, "minecraft:stone_bricks");
                    for (int y = street + 2; y < top; y++) {
                        g.put(p, y, q, frame ? "minecraft:stripped_birch_log" : "minecraft:glass");
                    }
                    g.put(p, top, q, "minecraft:stripped_birch_log[axis=y]");
                    continue;
                }
                g.put(p, top, q, (alongP ? (p - r.p0()) : (q - r.q0())) % 4 == 0 ? "minecraft:stripped_birch_log[axis=y]" : "minecraft:glass");
                int middle = alongP ? (r.q0() + r.q1()) / 2 : (r.p0() + r.p1()) / 2;
                int across = alongP ? q : p;
                boolean path = alongP ? (p == door[0]) : (q == door[1]);
                if (across == middle && !path) {
                    g.put(p, street, q, "minecraft:water");
                } else if (path || Math.abs(across - middle) == 3) {
                    g.put(p, street, q, "minecraft:coarse_dirt");
                } else {
                    g.put(p, street, q, "minecraft:farmland[moisture=7]");
                    int roll = random.nextInt(10);
                    g.put(p, street + 1, q, roll < 2 ? "minecraft:short_grass" : crops[Math.floorMod(Math.abs(across - middle) + Math.floorDiv(alongP ? p : q, 5), crops.length)]);
                }
            }
        }
        // The door: an opening in the front, with the stone sill kept as a step.
        g.put(door[0], street + 1, door[1], "minecraft:air");
        g.put(door[0], street + 2, door[1], "minecraft:air");
        g.put(door[0], street + 3, door[1], "minecraft:air");
        g.put(door[0], street, door[1], "minecraft:coarse_dirt");
        int mp = (r.p0() + r.p1()) / 2;
        int mq = (r.q0() + r.q1()) / 2;
        g.put(mp, top - 1, mq, "minecraft:lantern[hanging=true]");
        for (int p = r.p0() + 2; p < r.p1(); p += 4) {
            for (int q = r.q0() + 2; q < r.q1(); q += 4) {
                g.put(p, street + 3, q, ROOM_LIGHT);
            }
        }
    }
}
