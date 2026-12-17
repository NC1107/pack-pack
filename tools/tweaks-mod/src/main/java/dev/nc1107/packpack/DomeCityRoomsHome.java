package dev.nc1107.packpack;

import dev.nc1107.packpack.DomeCity.Dir;
import dev.nc1107.packpack.DomeCity.Rect;
import dev.nc1107.packpack.DomeCityBuildings.Building;
import dev.nc1107.packpack.DomeCityRooms.Item;
import dev.nc1107.packpack.DomeCityRooms.Room;
import java.util.ArrayList;
import java.util.List;
import java.util.Set;
import java.util.SplittableRandom;

/**
 * The family homes of the first dome's council town: a ground floor of kitchen, table and sitting corner in one of
 * three plans, and upstairs a main bedroom, a child's room or a study with a spare bed. Each room has one muted accent
 * colour, a rug, lamplight at three heights (a hung lantern, a lamp on the wall, a lamp or candles on a surface),
 * clutter on the surfaces and a small leftover of the day everybody left.
 */
final class DomeCityRoomsHome {

    /** A dim light a few blocks apart so the dark corners stay dark but nothing can spawn in them. */
    static final String FILL_LIGHT = "minecraft:light[level=6]";

    /** Block ids that give light, for counting a room's lamps. */
    static final Set<String> LAMPS = Set.of("minecraft:lantern", "minecraft:candle", "mcwlights:tavern_lantern",
            "mcwlights:tavern_wall_lantern", "mcwlights:copper_wall_candle_holder", "mcwlights:copper_low_candle_holder",
            "mcwlights:copper_small_chandelier", "cluttered:steampunk_lamp", "cluttered:honeycomb_lamp",
            "cluttered:flower_desk_lamp");

    /** Teal, rust and mustard: the one colour each house is accented in. */
    private static final String[] ACCENTS = {"cyan", "brown", "yellow"};
    private static final String[] BASES = {"light_gray", "gray"};
    private static final String[] FACINGS = {"north", "east", "south", "west"};

    private static final String SIDE_LAMPS = "cluttered:steampunk_lamp[facing={F}]";
    private static final String CANDLES = "minecraft:candle[candles=3,lit=true]";

    private DomeCityRoomsHome() {
    }

    /** What stands in one cell: its block, what rests on it, and what hangs on the wall above it. */
    record Piece(String state, String top, String high) {
        static Piece of(String state) {
            return new Piece(state, null, null);
        }

        static Piece on(String state, String top) {
            return new Piece(state, top, null);
        }

        static Piece under(String state, String top, String high) {
            return new Piece(state, top, high);
        }
    }

    /** The choices one room is dressed with. */
    private record Mood(String wood, String accent, String base, boolean small, SplittableRandom random) {
        String armchair() {
            return "interiors:" + accent + "_chair[armrests=both,cropped_back=false,facing={F}]";
        }

        String couch() {
            return "handcrafted:" + wood + "_couch[color=" + accent + ",facing={F},shape=single]";
        }

        String sideTable() {
            return "handcrafted:" + wood + "_side_table[color=none,facing={F}]";
        }

        String lamp() {
            return switch (random.nextInt(3)) {
                case 0 -> SIDE_LAMPS;
                case 1 -> "cluttered:honeycomb_lamp[facing={F}]";
                default -> CANDLES;
            };
        }

        String facing() {
            return FACINGS[random.nextInt(FACINGS.length)];
        }

        String clutter() {
            return switch (random.nextInt(8)) {
                case 0 -> "cluttered:stack_of_books[facing=" + facing() + "]";
                case 1 -> "cluttered:rover_mug[facing=" + facing() + "]";
                case 2 -> "cluttered:small_glass_jars[facing=" + facing() + "]";
                case 3 -> "cluttered:flower_tea_kettle[facing=" + facing() + "]";
                case 4 -> "minecraft:potted_fern";
                case 5 -> "dustydecorations:books[facing=" + facing() + ",texture=" + random.nextInt(3) + "]";
                case 6 -> "cluttered:pastry_plate[facing=" + facing() + "]";
                default -> "minecraft:potted_dead_bush";
            };
        }
    }

    static void furnish(Building b, Room room, int storey, boolean lootHere, String wood, SplittableRandom random) {
        Mood mood = new Mood(wood, ACCENTS[random.nextInt(ACCENTS.length)], BASES[random.nextInt(BASES.length)],
                room.inside.width() * room.inside.depth() < 24, random);
        if (lootHere) {
            room.alongWalls(List.of(Item.chest()), random);
        }
        rug(room, mood);
        boolean ground = storey == 0;
        if (ground && mood.small()) {
            dining(room, mood, "handcrafted:" + wood + "_chair[color=none,facing={F}]");
        }
        if (!ground || b.floors == 1) {
            if (ground) {
                bedroomCorner(room, mood);
            } else {
                switch (random.nextInt(3)) {
                    case 0 -> mainBedroom(room, mood);
                    case 1 -> childsRoom(room, mood);
                    default -> study(room, mood);
                }
            }
        }
        if (ground) {
            switch (random.nextInt(3)) {
                case 0 -> openPlan(room, mood);
                case 1 -> parlour(room, mood);
                default -> kitchenFirst(room, mood);
            }
        }
        decorate(room, mood, ground);
        lights(room, mood);
    }

    // ---- the three ground floors -----------------------------------------------------------------------------

    /** Kitchen along one wall, a table in the middle, a sitting corner with a couch between two lamps. */
    private static void openPlan(Room room, Mood m) {
        kitchenRun(room, m, 4);
        if (!m.small()) {
            dining(room, m, "cluttered:cottage_chair_cushioned[facing={F}]");
        }
        sittingRun(room, m, List.of(Piece.on(m.sideTable(), m.lamp()), Piece.of(m.couch()), Piece.on(m.sideTable(), CANDLES)));
        room.alongWalls(List.of(shelves(), Item.of(m.armchair())), m.random());
    }

    /** A parlour first: armchairs round a bookcase and the lamp, the kitchen a short run at the back. */
    private static void parlour(Room room, Mood m) {
        sittingRun(room, m, List.of(Piece.of(m.armchair()), Piece.of(m.couch()), Piece.of(m.armchair())));
        run(room, List.of(Piece.on(m.sideTable(), SIDE_LAMPS), Piece.on("minecraft:bookshelf", "minecraft:bookshelf"),
                Piece.on("minecraft:bookshelf", "minecraft:bookshelf")), m.random());
        kitchenRun(room, m, 3);
        if (!m.small()) {
            dining(room, m, "handcrafted:" + m.wood() + "_chair[color=none,facing={F}]");
        }
    }

    /** The kitchen is the heart of the house: a long run with pantry and drying meat, a bench table, a sewing corner. */
    private static void kitchenFirst(Room room, Mood m) {
        kitchenRun(room, m, 4);
        room.alongWalls(List.of(
                Item.on("farmersdelight:" + (m.wood().equals("oak") ? "oak" : "spruce") + "_cabinet[facing={F},open=false]", "farmersdelight:wooden_basket[facing=up]"),
                Item.on("minecraft:barrel[facing=up,open=false]", "dustydecorations:honey_jar[amount=2,facing=" + m.facing() + "]"),
                Item.of("dustydecorations:apple_barrel[facing={F}]"),
                Item.on("dustydecorations:burlap_sack[amount=2,facing={F}]", null),
                Item.on("handcrafted:" + m.wood() + "_side_table[color=none,facing={F}]", "cluttered:sewing_machine_antique[facing={F}]"),
                Item.of("cluttered:button_stool[facing={F}]"),
                Item.on("cluttered:traditional_radio[facing={F},has_record=false]", null)), m.random());
        if (!m.small()) {
            dining(room, m, "handcrafted:" + m.wood() + "_dining_bench[facing={F},shape=single]");
        }
        sittingRun(room, m, List.of(Piece.of(m.armchair()), Piece.on(m.sideTable(), m.lamp())));
    }

    // ---- the upstairs rooms ------------------------------------------------------------------------------------

    /** A sleeping corner for a house with only one floor: a bed with a lamp beside it. */
    private static void bedroomCorner(Room room, Mood m) {
        int[] head = bed(room, fancyBed(m), m.random());
        if (head != null) {
            beside(room, head, Piece.on("handcrafted:" + m.wood() + "_nightstand[color=none,facing={F}]", CANDLES));
        }
        run(room, List.of(Piece.of("handcrafted:" + m.wood() + "_cupboard[facing={F},type=1]")), m.random());
    }

    /** A double bed under the wall, a lamp each side, a wardrobe and a dresser with a mirror's worth of clutter. */
    private static void mainBedroom(Room room, Mood m) {
        int[] head = bed(room, fancyBed(m), m.random());
        if (head != null) {
            beside(room, head, Piece.on("handcrafted:" + m.wood() + "_nightstand[color=none,facing={F}]", m.lamp()));
            beside(room, head, Piece.on("handcrafted:" + m.wood() + "_nightstand[color=none,facing={F}]", "cluttered:stack_of_books[facing=" + m.facing() + "]"));
        }
        run(room, List.of(Piece.of("handcrafted:" + m.wood() + "_cupboard[facing={F},type=1]"),
                Piece.of("handcrafted:" + m.wood() + "_cupboard[facing={F},type=2]")), m.random());
        run(room, List.of(Piece.on("handcrafted:" + m.wood() + "_drawer[facing={F},shape=single,type=1]", "cluttered:small_glass_jars[facing=" + m.facing() + "]")), m.random());
        room.alongWalls(List.of(Item.on("minecraft:barrel[facing=up,open=false]", "dustydecorations:burlap_sack[amount=1,facing=" + m.facing() + "]"),
                Item.of("cluttered:fabric_bolts[facing={F}]")), m.random());
    }

    /** A small bed with a bear on it, toys on the floor and a night light someone left burning. */
    private static void childsRoom(Room room, Mood m) {
        int[] head = bed(room, "minecraft:" + m.accent() + "_bed[facing={FACING},occupied=false,part={PART}]", m.random());
        if (head != null) {
            beside(room, head, Piece.on("handcrafted:" + m.wood() + "_nightstand[color=none,facing={F}]", "cluttered:honeycomb_lamp[facing={F}]"));
            room.g.put(head[0] + Dir.values()[head[2]].dp, room.floorY + 2, head[1] + Dir.values()[head[2]].dq,
                    "cluttered:teddy_bear[facing=" + room.g.face(Dir.values()[head[2]]) + "]");
        }
        room.alongWalls(List.of(
                Item.on("minecraft:barrel[facing=up,open=false]", "dustydecorations:plushie[facing={F},texture=" + m.random().nextInt(9) + "]"),
                Item.on("dustydecorations:small_bookshelf[facing={F},texture=" + m.random().nextInt(3) + "]", null),
                Item.on("handcrafted:" + m.wood() + "_table[color=none,shape=single]", "cluttered:rubiks_cube[facing=" + m.facing() + ",solved=false]"),
                Item.of("cluttered:button_stool[facing={F}]"),
                Item.of("cluttered:button_stool[facing={F}]")), m.random());
    }

    /** A desk under the lamp, shelves of ledgers, a globe and a chart, and a narrow bed for the visiting aunt. */
    private static void study(Room room, Mood m) {
        int[] head = bed(room, "minecraft:" + m.accent() + "_bed[facing={FACING},occupied=false,part={PART}]", m.random());
        if (head != null) {
            beside(room, head, Piece.on("handcrafted:" + m.wood() + "_nightstand[color=none,facing={F}]", CANDLES));
        }
        run(room, List.of(Piece.on("handcrafted:" + m.wood() + "_desk[color=none,facing={A}]", "cluttered:flower_desk_lamp[facing={F}]"),
                Piece.on("handcrafted:" + m.wood() + "_desk[color=none,facing={A}]", "dustydecorations:scattered_papers[facing=" + m.facing() + ",texture=" + m.random().nextInt(4) + "]")), m.random());
        run(room, List.of(Piece.on("minecraft:bookshelf", "minecraft:bookshelf"),
                Piece.on("minecraft:bookshelf", "minecraft:bookshelf"), Piece.of("minecraft:lectern[facing={F},has_book=false,powered=false]")), m.random());
        room.alongWalls(List.of(Item.on("handcrafted:" + m.wood() + "_side_table[color=none,facing={F}]", "dustydecorations:vintage_globe[facing={F}]"),
                Item.of("handcrafted:" + m.wood() + "_chair[color=none,facing={F}]"),
                Item.on("minecraft:barrel[facing=up,open=false]", "cluttered:briefcase_blank[facing={F}]")), m.random());
    }

    // ---- placing things ------------------------------------------------------------------------------------------

    private static String fancyBed(Mood m) {
        String[] colours = {"blue", "light_gray", "cyan", "white", "gray"};
        String colour = m.random().nextBoolean() ? m.accent() : colours[m.random().nextInt(colours.length)];
        return "handcrafted:" + m.wood() + "_fancy_bed[color=" + colour + ",facing={FACING},occupied=false,part={PART},shape=single]";
    }

    private static Item shelves() {
        return Item.on("minecraft:bookshelf", "minecraft:bookshelf");
    }

    /** Whether a cell is against the wall that faces into the room the way {@code away} says. */
    private static boolean against(Rect in, int p, int q, Dir away) {
        return switch (away) {
            case OUT -> p == in.p0();
            case IN -> p == in.p1();
            case SIDE -> q == in.q0();
            case BACK -> q == in.q1();
        };
    }

    private static boolean windowBehind(Room room, int p, int q, Dir away) {
        return room.building.isWindow(p - away.dp, q - away.dq);
    }

    private static String face(Room room, String state, Dir away) {
        return state.replace("{F}", room.g.face(away)).replace("{A}", room.g.face(away.opposite()));
    }

    /** Sets pieces side by side along one wall, all facing into the room; false when no wall has room for them all. */
    static boolean run(Room room, List<Piece> pieces, SplittableRandom random) {
        int n = pieces.size();
        for (int[] cell : room.wallCells(random)) {
            Dir away = Dir.values()[cell[2]];
            Dir along = away.clockwise();
            int sign = random.nextBoolean() ? 1 : -1;
            for (int s : new int[]{sign, -sign}) {
                if (!fits(room, cell, away, along, s, n)) {
                    continue;
                }
                for (int i = 0; i < n; i++) {
                    int p = cell[0] + along.dp * s * i;
                    int q = cell[1] + along.dq * s * i;
                    Piece piece = pieces.get(i);
                    room.g.put(p, room.floorY + 1, q, face(room, piece.state(), away));
                    if (piece.top() != null) {
                        room.g.put(p, room.floorY + 2, q, face(room, piece.top(), away));
                    }
                    if (piece.high() != null && !windowBehind(room, p, q, away)) {
                        room.g.put(p, room.floorY + 3, q, face(room, piece.high(), away));
                    }
                    room.take(p, q);
                    room.topped.add(p * 4096L + q);
                }
                return true;
            }
        }
        return false;
    }

    private static boolean fits(Room room, int[] cell, Dir away, Dir along, int sign, int n) {
        for (int i = 0; i < n; i++) {
            int p = cell[0] + along.dp * sign * i;
            int q = cell[1] + along.dq * sign * i;
            if (!room.free(p, q) || !against(room.inside, p, q, away)) {
                return false;
            }
        }
        return true;
    }

    /** A bed head to the wall, the foot into the room, the way round its foot kept clear: its head cell, or null. */
    private static int[] bed(Room room, String template, SplittableRandom random) {
        for (int[] cell : room.wallCells(random)) {
            Dir away = Dir.values()[cell[2]];
            int fp = cell[0] + away.dp;
            int fq = cell[1] + away.dq;
            if (!room.free(cell[0], cell[1]) || !room.free(fp, fq) || windowBehind(room, cell[0], cell[1], away)) {
                continue;
            }
            String facing = room.g.face(away.opposite());
            room.g.put(cell[0], room.floorY + 1, cell[1], template.replace("{FACING}", facing).replace("{PART}", "head"));
            room.g.put(fp, room.floorY + 1, fq, template.replace("{FACING}", facing).replace("{PART}", "foot"));
            room.take(cell[0], cell[1]);
            room.take(fp, fq);
            room.take(fp + away.dp, fq + away.dq);
            return cell;
        }
        return null;
    }

    /** Puts a piece in the cell beside a bed's head along the wall, on whichever side is free. */
    private static void beside(Room room, int[] head, Piece piece) {
        Dir away = Dir.values()[head[2]];
        Dir along = away.clockwise();
        for (int s : new int[]{1, -1}) {
            int p = head[0] + along.dp * s;
            int q = head[1] + along.dq * s;
            if (room.free(p, q) && against(room.inside, p, q, away)) {
                room.g.put(p, room.floorY + 1, q, face(room, piece.state(), away));
                if (piece.top() != null) {
                    room.g.put(p, room.floorY + 2, q, face(room, piece.top(), away));
                }
                room.take(p, q);
                room.topped.add(p * 4096L + q);
                return;
            }
        }
    }

    private static void sittingRun(Room room, Mood m, List<Piece> pieces) {
        for (int n = pieces.size(); n >= 1; n--) {
            if (run(room, pieces.subList(0, n), m.random())) {
                return;
            }
        }
    }

    /** The kitchen: counters, a stove with its pot, a sink, cabinets and hanging pans along one wall. */
    private static void kitchenRun(Room room, Mood m, int length) {
        List<Piece> all = List.of(
                Piece.under("cluttered:kitchen_set_brown_counter[facing={F}]", "cluttered:flower_tea_kettle[facing={F}]", "cluttered:kitchen_set_brown_cabinet_glass[facing={F}]"),
                Piece.under("farmersdelight:stove[facing={F},lit=false]", "dustydecorations:big_cooking_pot[facing={F}]", "dustydecorations:pots_and_pans[amount=3,facing={F}]"),
                Piece.under("cluttered:kitchen_set_brown_counter[facing={F}]", "cluttered:small_glass_jars[facing={F}]", "cluttered:kitchen_set_brown_cabinet[facing={F}]"),
                Piece.under("cluttered:kitchen_set_brown_counter_sink[facing={F}]", "cluttered:salt_pepper_shakers[facing={F}]", "dustydecorations:hanging_knives[facing={F}]"));
        for (int n = length; n >= 2; n--) {
            if (run(room, all.subList(0, n), m.random())) {
                return;
            }
        }
    }

    /**
     * A table with chairs round it and supper still laid on it, in the middle of a room wide enough to walk past it,
     * otherwise against a wall with one chair.
     */
    private static void dining(Room room, Mood m, String chair) {
        String table = "handcrafted:" + m.wood() + "_table[color=none,shape=single]";
        String laid = m.small() ? CANDLES : m.random().nextBoolean() ? "cluttered:pastry_plate[facing=" + m.facing() + "]" : "cluttered:rover_mug[facing=" + m.facing() + "]";
        Rect in = room.inside;
        int p = (in.p0() + in.p1()) / 2;
        int q = (in.q0() + in.q1()) / 2;
        if (in.width() >= 5 && in.depth() >= 5) {
            if (!room.free(p, q)) {
                q += 1;
            }
            if (room.free(p, q)) {
                room.g.put(p, room.floorY + 1, q, table);
                room.g.put(p, room.floorY + 2, q, laid);
                room.take(p, q);
                int seats = 0;
                for (Dir dir : Dir.values()) {
                    int cp = p + dir.dp;
                    int cq = q + dir.dq;
                    if (seats < 3 && room.free(cp, cq)) {
                        room.g.put(cp, room.floorY + 1, cq, chair.replace("{F}", room.g.face(dir.opposite())));
                        room.take(cp, cq);
                        seats++;
                    }
                }
                return;
            }
        }
        for (int[] cell : room.wallCells(m.random())) {
            Dir away = Dir.values()[cell[2]];
            int cp = cell[0] + away.dp;
            int cq = cell[1] + away.dq;
            if (room.free(cell[0], cell[1]) && room.free(cp, cq)) {
                room.g.put(cell[0], room.floorY + 1, cell[1], table);
                room.g.put(cell[0], room.floorY + 2, cell[1], laid);
                room.g.put(cp, room.floorY + 1, cq, chair.replace("{F}", room.g.face(away.opposite())));
                room.take(cell[0], cell[1]);
                room.take(cp, cq);
                room.topped.add(cell[0] * 4096L + cell[1]);
                return;
            }
        }
    }

    // ---- the finishing ------------------------------------------------------------------------------------------

    /** A grey rug with the house's accent for a border, under whatever is put on top of it afterwards. */
    private static void rug(Room room, Mood m) {
        Rect in = room.inside;
        int mp = (in.p0() + in.p1()) / 2;
        int mq = (in.q0() + in.q1()) / 2;
        boolean alongQ = in.depth() >= in.width();
        int hp = alongQ ? 1 : 2;
        int hq = alongQ ? 2 : 1;
        for (int p = mp - hp; p <= mp + hp; p++) {
            for (int q = mq - hq; q <= mq + hq; q++) {
                if (!room.free(p, q)) {
                    continue;
                }
                boolean edge = p == mp - hp || p == mp + hp || q == mq - hq || q == mq + hq;
                room.g.put(p, room.floorY + 1, q, "minecraft:" + (edge ? m.accent() : m.base()) + "_carpet");
            }
        }
    }

    /** Things on the walls, a plant, a clock, a photograph, and the damp that got in over the years. */
    private static void decorate(Room room, Mood m, boolean ground) {
        SplittableRandom random = m.random();
        List<String> wall = new ArrayList<>(List.of(
                "supplementaries:clock_block[facing={F},two_faced=false]",
                "cluttered:polaroids_a[face=wall,facing={F}]",
                "cluttered:antique_map[face=wall,facing={F}]",
                "cluttered:hanging_shelves_plants[facing={F}]",
                "cluttered:polaroids_b[face=wall,facing={F}]",
                "handcrafted:" + m.wood() + "_shelf[facing={F},shape=single,type=" + (1 + random.nextInt(5)) + "]"));
        for (int i = wall.size() - 1; i > 0; i--) {
            int j = random.nextInt(i + 1);
            String t = wall.get(i);
            wall.set(i, wall.get(j));
            wall.set(j, t);
        }
        wall.add(0, random.nextBoolean() ? "mcwlights:tavern_wall_lantern[facing={F}]" : "mcwlights:copper_wall_candle_holder[facing={F}]");
        room.onWalls(wall.subList(0, 3 + (room.inside.width() > 6 ? 1 : 0)), random);
        room.alongWalls(List.of(Item.of(m.clutter()), Item.on("minecraft:barrel[facing=up,open=false]", m.clutter())), random);
        for (int[] corner : new int[][]{{room.inside.p0(), room.inside.q0()}, {room.inside.p0(), room.inside.q1()},
                {room.inside.p1(), room.inside.q0()}, {room.inside.p1(), room.inside.q1()}}) {
            if (room.free(corner[0], corner[1]) && random.nextInt(3) == 0) {
                room.g.put(corner[0], room.floorY + 1, corner[1], "minecraft:moss_carpet");
            }
        }
    }

    /** A lantern hung from the ceiling over the middle, a second at the far end of a long room, dim light and cobwebs. */
    private static void lights(Room room, Mood m) {
        SplittableRandom random = m.random();
        Rect in = room.inside;
        int ceiling = room.floorY + DomeCity.STOREY - 1;
        int mp = (in.p0() + in.p1()) / 2;
        int mq = (in.q0() + in.q1()) / 2;
        String hung = switch (random.nextInt(3)) {
            case 0 -> "mcwlights:tavern_lantern[hanging=true]";
            case 1 -> "mcwlights:copper_small_chandelier";
            default -> "minecraft:lantern[hanging=true]";
        };
        room.g.put(mp, ceiling, mq, hung);
        int[] ladder = room.building.ladder();
        if (in.depth() >= 8 || in.width() >= 9) {
            boolean alongQ = in.depth() >= in.width();
            int p = alongQ ? mp : (in.p0() + 1);
            int q = alongQ ? (in.q1() - 1) : mq;
            if (!(p == ladder[0] && q == ladder[1])) {
                room.g.put(p, ceiling, q, "minecraft:lantern[hanging=true]");
            }
        }
        for (int p = in.p0() + 1; p <= in.p1(); p += 4) {
            for (int q = in.q0() + 1; q <= in.q1(); q += 4) {
                String there = room.g.get(p, room.floorY + 3, q);
                boolean open = there == null || there.equals("minecraft:air");
                if (open && (p != mp || q != mq)) {
                    room.g.put(p, room.floorY + 3, q, FILL_LIGHT);
                }
            }
        }
        int[][] corners = {{in.p0(), in.q0()}, {in.p0(), in.q1()}, {in.p1(), in.q0()}, {in.p1(), in.q1()}};
        for (int[] corner : corners) {
            if (random.nextInt(3) == 0 && !(corner[0] == ladder[0] && corner[1] == ladder[1])) {
                room.g.put(corner[0], ceiling, corner[1], "minecraft:cobweb");
            }
        }
    }
}
