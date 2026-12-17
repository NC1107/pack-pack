package dev.nc1107.packpack;

import dev.nc1107.packpack.DomeCityRooms.Item;
import dev.nc1107.packpack.DomeCityRooms.Room;
import java.util.ArrayList;
import java.util.List;
import java.util.SplittableRandom;

/**
 * The stores' depot, kept the way a harbour warehouse is left: a counter with its register, scale and ledger, cargo
 * stacked along the walls with an aisle between, jars and tins on the shelves, the last manifests pinned to the board
 * and a few lamps hung low over the aisles.
 */
final class DomeCityRoomsDepot {

    private static final String[] AISLE_RUGS = {"minecraft:cyan_carpet", "minecraft:brown_carpet", "minecraft:gray_carpet"};

    private DomeCityRoomsDepot() {
    }

    static void furnish(Room room, boolean ground, boolean lootHere, SplittableRandom random) {
        List<Item> items = new ArrayList<>();
        if (lootHere) {
            items.add(Item.chest());
        }
        if (ground) {
            counter(items, random);
        }
        cargo(items, random);
        room.alongWalls(items, random);
        room.onWalls(wallPieces(random), random);
        room.table("another_furniture:spruce_table[facing=north,leg_1=true,leg_2=true,leg_3=true,leg_4=true]", "another_furniture:spruce_chair[facing={F}]");
        weighStation(room, random);
        room.rug(AISLE_RUGS[random.nextInt(AISLE_RUGS.length)], random);
        room.lights(random, false);
        chandeliers(room);
    }

    /** The counter: register open with a few coins left in the till, a ledger, the scale, the desk lamp. */
    private static void counter(List<Item> items, SplittableRandom random) {
        String counter = "handcrafted:spruce_counter[facing={F},counter=spruce_planks,type=1]";
        items.add(Item.on(counter, "dustydecorations:vintage_cash_register[facing={F}]"));
        items.add(Item.on(counter, "mcwlights:tavern_lantern[hanging=false]"));
        items.add(Item.on(counter, random.nextBoolean() ? "dustydecorations:books[facing={F},texture=" + random.nextInt(3) + "]"
                : "dustydecorations:scattered_gold_coins[facing={F},texture=" + random.nextInt(3) + "]"));
        items.add(Item.of("another_furniture:gray_tall_stool"));
        items.add(Item.on("another_furniture:spruce_drawer[facing={F},open=false]", "dustydecorations:paper_stack[facing={F}]"));
    }

    /** Sacks, barrels, crates and baskets, some stacked two high, set out along the walls. */
    private static void cargo(List<Item> items, SplittableRandom random) {
        String[] barrels = {"dustydecorations:cod_barrel[facing={F}]", "dustydecorations:potato_barrel[facing={F}]", "dustydecorations:dusty_decorations_barrel[facing={F}]"};
        items.add(Item.on("minecraft:barrel[facing=up,open=false]", "dustydecorations:burlap_sack[amount=3]"));
        items.add(Item.on("cluttered:cardboard_box_open[facing={F},open_state=closed]", "cluttered:cardboard_box_open[facing={F},open_state=full]"));
        items.add(Item.of(barrels[random.nextInt(barrels.length)]));
        items.add(Item.on("farmersdelight:rice_bag", "dustydecorations:coiled_rope[facing={F}]"));
        items.add(Item.on("dustydecorations:burlap_block", "dustydecorations:burlap_sack[amount=2]"));
        items.add(Item.of("dustydecorations:wicker_basket[facing={F}]"));
        items.add(Item.on("farmersdelight:spruce_cabinet[facing={F},open=false]", "cluttered:assorted_glass_jars[facing={F}]"));
        items.add(Item.on("minecraft:barrel[facing=up,open=false]", "dustydecorations:jars[facing={F},amount=" + (2 + random.nextInt(3)) + "]"));
        items.add(Item.of(barrels[random.nextInt(barrels.length)]));
        items.add(Item.on("cluttered:cardboard_box_open[facing={F},open_state=closed]", "dustydecorations:burlap_sack[amount=1]"));
        items.add(Item.of("dustydecorations:rusted_anchor[facing={F}]"));
    }

    /** Hung at eye height: the manifest board, tin shelves, a chart, a poster, a lifebuoy and a lantern on a bracket. */
    private static List<String> wallPieces(SplittableRandom random) {
        List<String> pieces = new ArrayList<>(List.of(
                "mcwlights:tavern_wall_lantern[facing={F}]",
                "supplementaries:notice_board[facing={F},has_book=false]",
                "dustydecorations:cluttered_small_shelf[facing={F},amount=" + (3 + random.nextInt(3)) + "]",
                "cluttered:antique_map[face=wall,facing={F}]",
                "mcwlights:tavern_wall_lantern[facing={F}]",
                "dustydecorations:posters[facing={F},texture=" + random.nextInt(11) + "]",
                "dustydecorations:cluttered_small_shelf[facing={F},amount=" + (2 + random.nextInt(4)) + "]",
                "dustydecorations:life_preserver[facing={F}]"));
        if (random.nextBoolean()) {
            pieces.add("dustydecorations:wooden_buoys[facing={F},texture=" + random.nextInt(3) + "]");
        }
        return pieces;
    }

    /** The scale on the middle table with a pile of the papers it was weighing for. */
    private static void weighStation(Room room, SplittableRandom random) {
        int p = (room.inside.p0() + room.inside.p1()) / 2;
        for (int q = (room.inside.q0() + room.inside.q1()) / 2; q <= (room.inside.q0() + room.inside.q1()) / 2 + 1; q++) {
            String below = room.g.get(p, room.floorY + 1, q);
            if (below != null && below.startsWith("another_furniture:spruce_table")) {
                room.g.put(p, room.floorY + 2, q, random.nextBoolean() ? "cluttered:analog_kitchen_scale[facing=north]"
                        : "dustydecorations:scattered_papers[facing=north,texture=" + random.nextInt(4) + "]");
                return;
            }
        }
    }

    /** Small iron chandeliers under the ceiling over the aisles: two along a long room, one in a short one. */
    private static void chandeliers(Room room) {
        int mp = (room.inside.p0() + room.inside.p1()) / 2;
        int mq = (room.inside.q0() + room.inside.q1()) / 2;
        List<int[]> spots = new ArrayList<>();
        if (room.inside.width() >= 9) {
            spots.add(new int[]{room.inside.p0() + room.inside.width() / 4, mq});
            spots.add(new int[]{room.inside.p1() - room.inside.width() / 4, mq});
        } else if (room.inside.depth() >= 9) {
            spots.add(new int[]{mp, room.inside.q0() + room.inside.depth() / 4});
            spots.add(new int[]{mp, room.inside.q1() - room.inside.depth() / 4});
        } else {
            spots.add(new int[]{mp, mq});
        }
        int[] ladder = room.building.ladder();
        int ceiling = room.floorY + DomeCity.STOREY - 1;
        for (int[] spot : spots) {
            if (spot[0] != ladder[0] || spot[1] != ladder[1]) {
                room.g.put(spot[0], ceiling, spot[1], "mcwlights:iron_small_chandelier");
            }
        }
    }
}
