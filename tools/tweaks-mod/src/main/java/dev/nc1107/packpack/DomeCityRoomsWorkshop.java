package dev.nc1107.packpack;

import dev.nc1107.packpack.DomeCity.Dir;
import dev.nc1107.packpack.DomeCity.Extra;
import dev.nc1107.packpack.DomeCityRooms.Item;
import dev.nc1107.packpack.DomeCityRooms.Room;
import java.util.ArrayList;
import java.util.List;
import java.util.SplittableRandom;

/**
 * The machine shop's interior: a forge corner with its flue, benches with the tools still out, parts in drawers and
 * jars, a board of blueprints, and an iron gantry under the ceiling, all lit by amber lamps over dark metal.
 */
final class DomeCityRoomsWorkshop {

    private static final String[] HANGING_LAMPS = {
        "mcw_lights:tavern_lantern[hanging=true]", "mcw_lights:chain_lantern[hanging=true]", "mcw_lights:covered_lantern[hanging=true]"};

    private DomeCityRoomsWorkshop() {
    }

    static void furnish(Room room, boolean ground, boolean lootHere, SplittableRandom random) {
        List<Item> items = new ArrayList<>();
        if (lootHere) {
            items.add(Item.chest());
        }
        if (ground) {
            forge(room, random);
        }
        items.add(Item.on("handcrafted:spruce_counter[facing={F},counter=smooth_stone,type=1]", "cluttered:steampunk_lamp[facing={F}]"));
        items.add(Item.of("another_furniture:gray_tall_stool"));
        items.add(Item.on("handcrafted:spruce_counter[facing={F},counter=smooth_stone,type=1]", "cluttered:assorted_glass_jars[facing={F}]"));
        items.add(Item.of("minecraft:grindstone[face=floor,facing={F}]"));
        items.add(Item.on("handcrafted:spruce_drawer[facing={F},shape=single,type=2]", "cluttered:filing_box[facing={F}]"));
        items.add(Item.on("minecraft:smithing_table", "cluttered:briefcase_blank[facing={F}]"));
        items.add(Item.on("minecraft:barrel[facing=up,open=false]", "dustydecorations:coiled_rope[facing={F}]"));
        items.add(Item.of("dustydecorations:burlap_sack[amount=3,facing={F}]"));
        items.add(Item.of("dustydecorations:empty_barrel[facing={F}]"));
        items.add(Item.on("another_furniture:spruce_drawer[facing={F},open=false]", "dustydecorations:jars[amount=4,facing={F}]"));
        if (ground) {
            items.add(Item.on("minecraft:barrel[facing=up,open=false]", "mcw_lights:iron_low_candle_holder"));
        }
        room.alongWalls(items, random);
        room.onWalls(List.of("mcw_lights:tavern_wall_lantern[facing={F}]",
                "supplementaries:blackboard[facing={F}]",
                "minecraft:spruce_wall_sign[facing={F}]",
                "dustydecorations:hanging_knives[facing={F}]",
                "cluttered:antique_map[face=wall,facing={F}]",
                "createdeco:decal_warning[face=wall,facing={F}]",
                "supplementaries:item_shelf[facing={F}]",
                "cluttered:darkwood_clock[facing={F}]"), random);
        jobTicket(room);
        workTable(room, random);
        room.rug("dustydecorations:burlap_carpet", random);
        room.lights(random, false);
        hangingLamps(room, random);
        gantry(room, random);
    }

    /** A blast furnace in a corner under a sheet-metal flue, an anvil beside it and a quench tank, on a dark floor. */
    private static void forge(Room room, SplittableRandom random) {
        int[][] corners = {{room.inside.p0(), room.inside.q0()}, {room.inside.p0(), room.inside.q1()},
            {room.inside.p1(), room.inside.q0()}, {room.inside.p1(), room.inside.q1()}};
        int start = random.nextInt(corners.length);
        for (int i = 0; i < corners.length; i++) {
            int[] c = corners[(start + i) % corners.length];
            int stepQ = c[1] == room.inside.q0() ? 1 : -1;
            Dir wall = c[0] == room.inside.p0() ? Dir.OUT : Dir.IN;
            if (!room.free(c[0], c[1]) || !room.free(c[0], c[1] + stepQ)) {
                continue;
            }
            String facing = room.g.face(wall);
            room.g.put(c[0], room.floorY + 1, c[1], "minecraft:blast_furnace[facing=" + facing + ",lit=false]");
            for (int y = room.floorY + 2; y <= room.floorY + 4; y++) {
                room.g.put(c[0], y, c[1], "createdeco:copper_sheet_metal[axis=y]");
            }
            room.g.put(c[0], room.floorY, c[1], "minecraft:deepslate_tiles");
            room.take(c[0], c[1]);
            room.topped.add(c[0] * 4096L + c[1]);
            room.g.put(c[0], room.floorY + 1, c[1] + stepQ, "minecraft:chipped_anvil[facing=" + room.g.face(wall.clockwise()) + "]");
            room.g.put(c[0], room.floorY, c[1] + stepQ, "minecraft:deepslate_tiles");
            room.take(c[0], c[1] + stepQ);
            if (room.free(c[0], c[1] + 2 * stepQ)) {
                room.g.put(c[0], room.floorY + 1, c[1] + 2 * stepQ, "minecraft:water_cauldron[level=3]");
                room.g.put(c[0], room.floorY, c[1] + 2 * stepQ, "minecraft:deepslate_tiles");
                room.take(c[0], c[1] + 2 * stepQ);
            }
            return;
        }
    }

    /** The order still pinned up where the last job was left. */
    private static void jobTicket(Room room) {
        for (int p = room.inside.p0(); p <= room.inside.p1(); p++) {
            for (int q = room.inside.q0(); q <= room.inside.q1(); q++) {
                String state = room.g.get(p, room.floorY + 2, q);
                if (state != null && state.startsWith("minecraft:spruce_wall_sign")) {
                    room.g.extra(p, room.floorY + 2, q, Extra.sign("JOB 41", "pump seal, hall", "not collected", "- back soon"));
                }
            }
        }
    }

    /** The work table in the middle with a lamp or a litter of papers on it, and stools. */
    private static void workTable(Room room, SplittableRandom random) {
        if (room.inside.width() < 5 || room.inside.depth() < 5) {
            return;
        }
        int p = (room.inside.p0() + room.inside.p1()) / 2;
        int q = (room.inside.q0() + room.inside.q1()) / 2;
        if (!room.free(p, q)) {
            q += 1;
        }
        if (!room.free(p, q)) {
            return;
        }
        String[] tops = {"mcw_lights:iron_low_candle_holder", "cluttered:scattered_papers[facing=north]",
            "dustydecorations:book_stack[facing=east]", "cluttered:office_supplies_a[facing=south]"};
        room.g.put(p, room.floorY + 1, q, "handcrafted:spruce_table[color=none,shape=single]");
        room.g.put(p, room.floorY + 2, q, tops[random.nextInt(tops.length)]);
        room.take(p, q);
        for (Dir dir : new Dir[]{Dir.SIDE, Dir.BACK}) {
            int cp = p + dir.dp;
            int cq = q + dir.dq;
            if (room.free(cp, cq)) {
                room.g.put(cp, room.floorY + 1, cq, "another_furniture:gray_tall_stool");
                room.take(cp, cq);
            }
        }
    }

    /** A lamp under the ceiling at the middle and over the work table's side, so the room has pools of light. */
    private static void hangingLamps(Room room, SplittableRandom random) {
        int ceiling = room.floorY + DomeCity.STOREY - 1;
        int mp = (room.inside.p0() + room.inside.p1()) / 2;
        int mq = (room.inside.q0() + room.inside.q1()) / 2;
        room.g.put(mp, ceiling, mq, HANGING_LAMPS[random.nextInt(HANGING_LAMPS.length)]);
    }

    private static boolean isAir(String state) {
        return state == null || "minecraft:air".equals(state);
    }

    /** An iron gantry along the back wall just under the ceiling, clear of the ladder: a catwalk the crane crews used. */
    private static void gantry(Room room, SplittableRandom random) {
        if (random.nextInt(4) == 0) {
            return;
        }
        Dir back = room.building.front.opposite();
        int[] ladder = room.building.ladder();
        int y = room.floorY + DomeCity.STOREY - 1;
        for (int p = room.inside.p0(); p <= room.inside.p1(); p++) {
            for (int q = room.inside.q0(); q <= room.inside.q1(); q++) {
                boolean onBack = switch (back) {
                    case OUT -> p == room.inside.p1();
                    case IN -> p == room.inside.p0();
                    case SIDE -> q == room.inside.q1();
                    case BACK -> q == room.inside.q0();
                };
                boolean nearLadder = Math.abs(p - ladder[0]) <= 1 && Math.abs(q - ladder[1]) <= 1;
                if (onBack && !nearLadder && isAir(room.g.get(p, y, q))) {
                    room.g.put(p, y, q, "createdeco:industrial_iron_catwalk");
                }
            }
        }
    }
}
