package dev.nc1107.packpack;

import dev.nc1107.packpack.DomeCity.Dir;
import dev.nc1107.packpack.DomeCityBuildings.Building;
import dev.nc1107.packpack.DomeCityRooms.Item;
import dev.nc1107.packpack.DomeCityRooms.Room;
import java.util.ArrayList;
import java.util.List;
import java.util.SplittableRandom;

/**
 * The council's offices as they were left: a reception counter and waiting chairs on the ground floor, rows of desks with
 * brass lamps and paperwork, filing drawers along the walls, and on the top floor the manager's desk and a map table.
 * Each office has one muted accent colour and its own mix of clutter.
 */
final class DomeCityRoomsOffice {

    private static final String[] ACCENTS = {"cyan", "brown", "yellow"};
    private static final String[] DESK_CLUTTER = {
            "cluttered:paper_pile[facing={F}]", "dustydecorations:ink_and_quill[facing={F}]", "cluttered:envelope_stack[facing={F}]",
            "cluttered:book_open[facing={F}]", "dustydecorations:paper_stack[facing={F}]", "cluttered:rover_mug[facing={F}]",
            "cluttered:scattered_papers[facing={F}]", "cluttered:stack_of_books[facing={F}]", "cluttered:filing_box[facing={F}]"};

    private DomeCityRoomsOffice() {
    }

    static void furnish(Room room, int storey, boolean lootHere, SplittableRandom random) {
        Building b = room.building;
        String wood = b.quarter == DomeCity.Quarter.CIVIC ? "dark_oak" : random.nextBoolean() ? "spruce" : "oak";
        String accent = ACCENTS[random.nextInt(ACCENTS.length)];
        boolean reception = storey == 0;
        boolean top = storey == b.floors - 1;

        if (lootHere) {
            room.alongWalls(List.of(Item.chest()), random);
        }
        if (reception) {
            reception(room, wood, accent, random);
        }
        if (top) {
            managersRoom(room, wood, random);
        }
        deskRow(room, wood, reception ? 2 : top ? 1 : 3, random);
        storage(room, wood, reception || top ? 2 : 3, random);
        wallDecor(room, wood, random);
        room.rug("minecraft:" + accent + "_carpet", random);
        room.lights(random, false);
        hangLanterns(room, random);
    }

    private static void reception(Room room, String wood, String accent, SplittableRandom random) {
        String counter = "handcrafted:" + wood + "_counter[facing={F},counter=" + wood + "_planks,type=1]";
        List<Item> items = new ArrayList<>();
        items.add(Item.on(counter, "dustydecorations:vintage_cash_register[facing={F}]"));
        items.add(Item.on(counter, random.nextBoolean() ? "cluttered:briefcase_blank[facing={F}]" : "another_furniture:service_bell"));
        items.add(Item.of("interiors:" + accent + "_chair[facing={F}]"));
        items.add(Item.of("interiors:" + accent + "_chair[facing={F}]"));
        items.add(Item.on("handcrafted:" + wood + "_nightstand[facing={F},color=none]", "cluttered:newspaper_pile_short[facing={F}]"));
        if (random.nextBoolean()) {
            items.add(Item.on(counter, "cluttered:coffee_grinder[facing={F}]"));
            items.add(Item.on("minecraft:barrel[facing=up,open=false]", "supplementaries:jar"));
        }
        room.alongWalls(items, random);
    }

    /** The manager's desk in the middle of the room with the old chart of the council's pumps spread across it. */
    private static void managersRoom(Room room, String wood, SplittableRandom random) {
        var in = room.inside;
        if (in.width() < 5 || in.depth() < 5) {
            return;
        }
        int p = (in.p0() + in.p1()) / 2;
        int q = (in.q0() + in.q1()) / 2;
        if (!room.free(p, q)) {
            q += 1;
        }
        if (!room.free(p, q)) {
            return;
        }
        room.g.put(p, room.floorY + 1, q, "handcrafted:" + wood + "_desk[facing=north,color=none]");
        room.g.put(p, room.floorY + 2, q, "cluttered:antique_map[face=floor,facing=" + room.g.face(Dir.values()[random.nextInt(4)]) + "]");
        room.take(p, q);
        room.topped.add(p * 4096L + q);
        for (Dir dir : new Dir[]{Dir.SIDE, Dir.BACK}) {
            int cp = p + dir.dp;
            int cq = q + dir.dq;
            if (room.free(cp, cq)) {
                room.g.put(cp, room.floorY + 1, cq, "handcrafted:" + wood + "_chair[facing=" + room.g.face(dir.opposite()) + ",color=none]");
                room.take(cp, cq);
            }
        }
    }

    /** Desks against the walls, each with a chair pulled up to it, the first with a brass lamp and the rest with paperwork. */
    private static void deskRow(Room room, String wood, int count, SplittableRandom random) {
        int placed = 0;
        for (int[] cell : room.wallCells(random)) {
            if (placed == count) {
                return;
            }
            Dir away = Dir.values()[cell[2]];
            int fp = cell[0] + away.dp;
            int fq = cell[1] + away.dq;
            if (!room.free(cell[0], cell[1]) || !room.free(fp, fq)) {
                continue;
            }
            room.g.put(cell[0], room.floorY + 1, cell[1], "handcrafted:" + wood + "_desk[facing=" + room.g.face(away.opposite()) + ",color=none]");
            String top = placed == 0 ? "cluttered:steampunk_lamp[facing={F}]" : DESK_CLUTTER[random.nextInt(DESK_CLUTTER.length)];
            room.g.put(cell[0], room.floorY + 2, cell[1], top.replace("{F}", room.g.face(away)));
            room.topped.add(cell[0] * 4096L + cell[1]);
            room.g.put(fp, room.floorY + 1, fq, "handcrafted:" + wood + "_chair[facing=" + room.g.face(away.opposite()) + ",color=none]");
            room.take(cell[0], cell[1]);
            room.take(fp, fq);
            placed++;
        }
    }

    private static void storage(Room room, String wood, int count, SplittableRandom random) {
        List<Item> pool = List.of(
                Item.on("another_furniture:" + wood + "_drawer[facing={F},open=false]", "cluttered:filing_box[facing={F}]"),
                Item.on("handcrafted:" + wood + "_drawer[facing={F},shape=single,type=2]", "mcwlights:golden_candle_holder"),
                Item.of("minecraft:bookshelf"),
                Item.of("handcrafted:" + wood + "_cupboard[facing={F},type=1]"),
                Item.on("another_furniture:" + wood + "_drawer[facing={F},open=false]", "cluttered:stack_of_books[facing={F}]"),
                Item.of("minecraft:bookshelf"));
        int start = random.nextInt(pool.size());
        List<Item> items = new ArrayList<>();
        for (int i = 0; i < count + 1; i++) {
            items.add(pool.get((start + i) % pool.size()));
        }
        room.alongWalls(items, random);
    }

    /** Lamps and notices on the walls where nothing stands: the two lanterns first, then a mix that differs between offices. */
    private static void wallDecor(Room room, String wood, SplittableRandom random) {
        List<String> others = new ArrayList<>(List.of(
                "supplementaries:notice_board[facing={F},has_book=false]",
                "cluttered:darkwood_clock[facing={F}]",
                "cluttered:antique_map[face=wall,facing={F}]",
                "another_furniture:" + wood + "_shelf[facing={F},horizontal=single]",
                "supplementaries:blackboard[facing={F}]",
                "supplementaries:item_shelf[facing={F}]"));
        List<String> states = new ArrayList<>(List.of("mcwlights:tavern_wall_lantern[facing={F}]"));
        for (int i = 0; i < 3; i++) {
            states.add(others.remove(random.nextInt(others.size())));
        }
        states.add("mcwlights:tavern_wall_lantern[facing={F}]");
        room.onWalls(states, random);
    }

    /** Two lanterns hanging from the ceiling, over the middle of the room and over a corner of it. */
    private static void hangLanterns(Room room, SplittableRandom random) {
        var in = room.inside;
        int ceiling = room.floorY + DomeCity.STOREY - 1;
        int[] ladder = room.building.ladder();
        int mp = (in.p0() + in.p1()) / 2;
        int mq = (in.q0() + in.q1()) / 2;
        int cp = random.nextBoolean() ? in.p0() + 1 : in.p1() - 1;
        int cq = random.nextBoolean() ? in.q0() + 1 : in.q1() - 1;
        for (int[] at : new int[][]{{mp, mq}, {cp, cq}}) {
            if (at[0] != ladder[0] || at[1] != ladder[1]) {
                room.g.put(at[0], ceiling, at[1], "mcwlights:tavern_lantern[hanging=true]");
            }
        }
    }
}
