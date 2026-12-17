package dev.nc1107.packpack;

import dev.nc1107.packpack.DomeCity.Dir;
import dev.nc1107.packpack.DomeCity.Extra;
import dev.nc1107.packpack.DomeCityBuildings.Building;
import dev.nc1107.packpack.DomeCityRooms.Item;
import dev.nc1107.packpack.DomeCityRooms.Room;
import java.util.ArrayList;
import java.util.List;
import java.util.SplittableRandom;

/**
 * The dome's infirmary, left the way the nurses left it: a waiting room with benches and a reception counter on the
 * ground floor, wards with white-sheeted beds, bedside lamps and folding screens above, a dispensary of jars and
 * bottles and a washbasin, in pale clean colours under warm lamplight with a little rust and dust.
 */
final class DomeCityRoomsClinic {

    private static final String[] ACCENTS = {"cyan", "brown", "yellow"};

    private static final String COUNTER = "cluttered:kitchen_set_white_counter[facing={F}]";

    private DomeCityRoomsClinic() {
    }

    static void furnish(Room room, Building b, int storey, boolean lootHere, SplittableRandom random) {
        boolean reception = storey == 0;
        String accent = ACCENTS[random.nextInt(ACCENTS.length)];
        room.lights(random, false);
        hang(room, random);
        Walls walls = new Walls(room, random);

        int beds = reception ? (b.floors > 1 ? 1 : 3) : 3;
        for (int i = 0; i < beds; i++) {
            bay(room, random, i < 2);
        }

        List<Item> items = new ArrayList<>();
        if (lootHere) {
            items.add(Item.chest());
        }
        if (reception) {
            items.add(Item.on(COUNTER, "cluttered:paper_pile[facing={F}]"));
            items.add(Item.on(COUNTER, "another_furniture:service_bell"));
            items.add(Item.of("handcrafted:birch_bench[facing={F},color=white,shape=single]"));
            items.add(Item.of("handcrafted:birch_bench[facing={F},color=white,shape=single]"));
            items.add(Item.of("interiors:light_gray_chair[facing={F},armrests=none,cropped_back=false]"));
            items.add(Item.on("handcrafted:birch_side_table[facing={F},color=none]", "handcrafted:stackable_book[books=2,facing={F},seed=17]"));
            items.add(Item.of("minecraft:potted_dead_bush"));
        }
        items.add(Item.on("cluttered:kitchen_set_white_counter_sink[facing={F}]", "handcrafted:white_bowl[facing={F},pieces=2]"));
        items.add(Item.on("handcrafted:birch_cupboard[facing={F},type=1]", "dustydecorations:jars[amount=4,facing={F}]"));
        items.add(Item.on(COUNTER, random.nextBoolean() ? "minecraft:brewing_stand" : "cluttered:assorted_glass_jars[facing={F}]"));
        items.add(Item.on("handcrafted:birch_drawer[facing={F},shape=single,type=1]", "cluttered:small_glass_jars[facing={F}]"));
        if (!reception) {
            items.add(Item.on("handcrafted:birch_cupboard[facing={F},type=2]", "minecraft:candle[candles=3,lit=true]"));
            items.add(Item.of("cluttered:rover_stool[facing={F},occupied=false]"));
        } else {
            items.add(Item.on(COUNTER, "minecraft:candle[candles=2,lit=true]"));
        }
        room.alongWalls(items, random);

        for (String wall : wallPieces(reception, random)) {
            walls.place(wall, null);
        }
        if (reception) {
            walls.place("minecraft:birch_wall_sign[facing={F}]", Extra.sign("INFIRMARY", "walk-ins welcome", "nurse on rounds", "ring for service"));
        } else {
            walls.place("minecraft:birch_wall_sign[facing={F}]", Extra.sign("WARD", "visiting hours", "noon to two", "quiet please"));
        }

        room.rug("minecraft:" + accent + "_carpet", random);
        if (reception) {
            int[] door = b.door();
            room.g.put(door[0] - b.front.dp, room.floorY + 1, door[1] - b.front.dq, "supplementaries:doormat[facing=" + room.g.face(b.front) + "]");
        }
        scatterPapers(room, random);
    }

    /** One light hanging under the ceiling over the middle of the room, a different make from room to room. */
    private static void hang(Room room, SplittableRandom random) {
        int mp = (room.inside.p0() + room.inside.p1()) / 2;
        int mq = (room.inside.q0() + room.inside.q1()) / 2;
        String[] lamps = {"mcwlights:chain_lantern[hanging=true]", "mcwlights:bell_lantern[hanging=true]", "mcwlights:copper_small_chandelier"};
        room.g.put(mp, room.floorY + DomeCity.STOREY - 1, mq, lamps[random.nextInt(lamps.length)]);
    }

    private static List<String> wallPieces(boolean reception, SplittableRandom random) {
        List<String> pieces = new ArrayList<>();
        pieces.add("dustydecorations:cluttered_small_shelf[amount=" + (2 + random.nextInt(4)) + ",facing={F}]");
        pieces.add("supplementaries:item_shelf[facing={F}]");
        pieces.add("supplementaries:copper_wall_sconce[facing={F},lit=true]");
        pieces.add("supplementaries:clock_block[facing={F},two_faced=false]");
        pieces.add(random.nextBoolean() ? "mcwlights:wall_lantern[facing={F}]" : "mcwlights:tavern_wall_lantern[facing={F}]");
        pieces.add(reception ? "supplementaries:notice_board[facing={F},has_book=false]" : "supplementaries:blackboard[facing={F}]");
        pieces.add("supplementaries:copper_wall_sconce[facing={F},lit=true]");
        return pieces;
    }

    /** A bed with its head to the wall, a nightstand and lamp on one side and, in places, a folding screen on the other. */
    private static void bay(Room room, SplittableRandom random, boolean screen) {
        for (int[] cell : room.wallCells(random)) {
            Dir away = Dir.values()[cell[2]];
            int fp = cell[0] + away.dp;
            int fq = cell[1] + away.dq;
            if (!room.free(cell[0], cell[1]) || !room.free(fp, fq)) {
                continue;
            }
            String facing = room.g.face(away.opposite());
            room.g.put(cell[0], room.floorY + 1, cell[1], "minecraft:white_bed[facing=" + facing + ",part=head,occupied=false]");
            room.g.put(fp, room.floorY + 1, fq, "minecraft:white_bed[facing=" + facing + ",part=foot,occupied=false]");
            room.take(cell[0], cell[1]);
            room.take(fp, fq);
            room.take(fp + away.dp, fq + away.dq);
            Dir side = away.clockwise();
            int np = cell[0] + side.dp;
            int nq = cell[1] + side.dq;
            if (room.free(np, nq)) {
                room.g.put(np, room.floorY + 1, nq, "handcrafted:birch_nightstand[facing=" + room.g.face(away) + ",color=none]");
                room.g.put(np, room.floorY + 2, nq, "cluttered:steampunk_lamp[facing=" + room.g.face(away) + "]");
                room.topped.add(np * 4096L + nq);
                room.take(np, nq);
            }
            int sp = cell[0] - side.dp;
            int sq = cell[1] - side.dq;
            if (screen && room.free(sp, sq)) {
                String door = "cluttered:wooden_screen_door[facing=" + room.g.face(side) + ",hinge=left,open=false,half=";
                room.g.put(sp, room.floorY + 1, sq, door + "lower]");
                room.g.put(sp, room.floorY + 2, sq, door + "upper]");
                room.topped.add(sp * 4096L + sq);
                room.take(sp, sq);
            }
            return;
        }
    }

    /** A few sheets of paper dropped on the floor where nobody has put anything since. */
    private static void scatterPapers(Room room, SplittableRandom random) {
        int placed = 0;
        for (int[] cell : room.wallCells(random)) {
            if (placed == 2) {
                return;
            }
            if (room.free(cell[0], cell[1]) && room.g.get(cell[0], room.floorY + 1, cell[1]) == null) {
                room.g.put(cell[0], room.floorY + 1, cell[1], "dustydecorations:scattered_papers[facing=" + room.g.face(Dir.values()[cell[2]]) + ",texture=" + random.nextInt(4) + "]");
                placed++;
            }
        }
    }

    /** Wall-hung pieces at head height, never on a window, a door, the ladder or over something standing on a surface. */
    private static final class Walls {
        private final Room room;
        private final List<int[]> cells;
        private int next;

        Walls(Room room, SplittableRandom random) {
            this.room = room;
            this.cells = room.wallCells(random);
        }

        void place(String state, Extra extra) {
            Building b = room.building;
            int[] ladder = b.ladder();
            int[] door = b.door();
            int[] back = b.backDoor();
            boolean backDoor = b.quarter == DomeCity.Quarter.CIVIC;
            while (next < cells.size()) {
                int[] cell = cells.get(next++);
                Dir away = Dir.values()[cell[2]];
                int wp = cell[0] - away.dp;
                int wq = cell[1] - away.dq;
                boolean byDoor = Math.abs(wp - door[0]) + Math.abs(wq - door[1]) <= 1
                        || backDoor && Math.abs(wp - back[0]) + Math.abs(wq - back[1]) <= 1;
                boolean byLadder = Math.abs(cell[0] - ladder[0]) + Math.abs(cell[1] - ladder[1]) <= 1;
                if (byDoor || byLadder || b.isWindow(wp, wq) || room.topped.contains(cell[0] * 4096L + cell[1])) {
                    continue;
                }
                room.g.put(cell[0], room.floorY + 2, cell[1], state.replace("{F}", room.g.face(away)));
                if (extra != null) {
                    room.g.extra(cell[0], room.floorY + 2, cell[1], extra);
                }
                room.topped.add(cell[0] * 4096L + cell[1]);
                return;
            }
        }
    }
}
