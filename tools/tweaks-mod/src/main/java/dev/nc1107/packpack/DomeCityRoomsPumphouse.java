package dev.nc1107.packpack;

import dev.nc1107.packpack.DomeCityRooms.Item;
import dev.nc1107.packpack.DomeCityRooms.Room;
import java.util.ArrayList;
import java.util.List;
import java.util.SplittableRandom;

/**
 * The dome's water and pressure plant, dressed as a place its keepers worked in: a control desk with its gauges and
 * a lamp, a log table and stool, a tool locker, pipe brackets with a valve wheel, warning plates and a clock on the
 * walls, work lamps hanging over the machinery and a damp mat where the floor was always wet.
 */
final class DomeCityRoomsPumphouse {

    private static final String COUNTER = "handcrafted:spruce_counter[facing={F},counter=smooth_stone,type=1]";
    private static final String STOOL = "another_furniture:gray_tall_stool";

    private DomeCityRoomsPumphouse() {
    }

    static void dress(Room room, boolean ground, SplittableRandom random) {
        List<Item> items = new ArrayList<>();
        items.add(Item.on(COUNTER, random.nextBoolean() ? "cluttered:traditional_radio[facing={F},has_record=false]"
                : "cluttered:steampunk_lamp[facing={F},waterlogged=false]"));
        items.add(Item.on(COUNTER, "cluttered:steampunk_lamp[facing={F},waterlogged=false]"));
        items.add(Item.of(STOOL));
        items.add(Item.on("farmersdelight:spruce_cabinet[facing={F},open=false]", "dustydecorations:coiled_rope[facing={F},waterlogged=false]"));
        items.add(Item.on("handcrafted:spruce_drawer[facing={F},shape=single,type=2]", "cluttered:filing_box[facing={F},waterlogged=false]"));
        items.add(Item.on("createdeco:copper_support[facing=up,waterlogged=false]", "supplementaries:crank[facing=up]"));
        items.add(Item.on("minecraft:barrel[facing=up,open=false]", "dustydecorations:jars[amount=3,facing={F},waterlogged=false]"));
        items.add(Item.of("dustydecorations:empty_barrel[facing={F},waterlogged=false]"));
        items.add(Item.of("minecraft:lever[face=floor,facing={F},powered=false]"));
        if (!ground) {
            items.add(Item.of("createdeco:brass_catwalk"));
        }
        room.alongWalls(items, random);
        room.onWalls(List.of("createdeco:orange_placard[face=wall,facing={F},powered=false,waterlogged=false]",
                "supplementaries:clock_block[facing={F},two_faced=false]",
                "mcwlights:chain_wall_lantern[facing={F}]",
                "supplementaries:notice_board[facing={F},has_book=false]",
                "createdeco:orange_placard[face=wall,facing={F},powered=false,waterlogged=false]",
                "supplementaries:waxed_copper_wall_sconce[facing={F},lit=true]"), random);
        room.table("handcrafted:spruce_table[color=none,shape=single]", STOOL);
        logBook(room);
        room.rug("minecraft:gray_carpet", random);
        hangWorkLamps(room);
        lightWithoutBreakingTanks(room, random);
    }

    /** The shared invisible lights sit at head height, which is inside a tank: put the tank back where one was. */
    private static void lightWithoutBreakingTanks(Room room, SplittableRandom random) {
        int y = room.floorY + 3;
        List<int[]> tanks = new ArrayList<>();
        for (int p = room.inside.p0(); p <= room.inside.p1(); p++) {
            for (int q = room.inside.q0(); q <= room.inside.q1(); q++) {
                if ("minecraft:oxidized_copper".equals(room.g.get(p, y, q))) {
                    tanks.add(new int[]{p, q});
                }
            }
        }
        room.lights(random, false);
        for (int[] tank : tanks) {
            room.g.put(tank[0], y, tank[1], "minecraft:oxidized_copper");
        }
    }

    /** The plant's log lying open on its table. */
    private static void logBook(Room room) {
        for (int p = room.inside.p0(); p <= room.inside.p1(); p++) {
            for (int q = room.inside.q0(); q <= room.inside.q1(); q++) {
                String state = room.g.get(p, room.floorY + 1, q);
                if (state != null && state.startsWith("handcrafted:spruce_table")) {
                    room.g.put(p, room.floorY + 2, q, "dustydecorations:books[facing=north,texture=1,waterlogged=false]");
                }
            }
        }
    }

    /** Lanterns on short chains over the machinery, at cells nothing else hangs from. */
    private static void hangWorkLamps(Room room) {
        int ceiling = room.floorY + DomeCity.STOREY - 1;
        int mp = (room.inside.p0() + room.inside.p1()) / 2;
        int[][] spots = {{mp, room.inside.q0() + 1}, {mp, room.inside.q1() - 1}, {room.inside.p0() + 1, room.inside.q0() + 1}};
        int hung = 0;
        for (int[] spot : spots) {
            String above = room.g.get(spot[0], ceiling, spot[1]);
            boolean open = above == null || above.equals("minecraft:air");
            if (hung < 2 && room.inside.contains(spot[0], spot[1]) && open) {
                room.g.put(spot[0], ceiling, spot[1], "mcwlights:bell_lantern[hanging=true]");
                hung++;
            }
        }
        int mq = (room.inside.q0() + room.inside.q1()) / 2;
        String middle = room.g.get(mp, ceiling, mq);
        if (middle == null || middle.equals("minecraft:air")) {
            room.g.put(mp, ceiling, mq, "mcwlights:copper_small_chandelier");
        }
    }
}
