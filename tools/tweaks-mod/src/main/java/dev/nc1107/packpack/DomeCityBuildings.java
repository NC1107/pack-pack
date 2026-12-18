package dev.nc1107.packpack;

import dev.nc1107.packpack.DomeCity.Dir;
import dev.nc1107.packpack.DomeCity.Extra;
import dev.nc1107.packpack.DomeCity.Painter;
import dev.nc1107.packpack.DomeCity.Plan;
import dev.nc1107.packpack.DomeCity.Quarter;
import dev.nc1107.packpack.DomeCity.Rect;
import java.util.ArrayList;
import java.util.List;
import java.util.SplittableRandom;

/**
 * The buildings of the first dome's city: a box of storeys five blocks apart with a parapet, windows and a door to
 * the street it faces, a ladder up through the floors, and rooms furnished for what the building was. Everything
 * stands on something: furniture on floors, lanterns under ceilings, cobwebs in corners, so no block of it hangs.
 */
final class DomeCityBuildings {

    enum Kind {
        OFFICE, ARCHIVE, CLINIC, DEPOT, HOME, GREENHOUSE, WORKSHOP, PUMPHOUSE, YARD
    }

    /** The blocks a building is made of. */
    record Style(String wall, String worn, String pillar, String trim, String floor, String roof, String window, String door) {
    }

    static Style styleOf(Quarter quarter, Kind kind, SplittableRandom random) {
        return switch (quarter) {
            case CIVIC -> switch (random.nextInt(4)) {
                case 0 -> new Style("minecraft:calcite", "minecraft:diorite", "minecraft:polished_deepslate", "minecraft:dark_prismarine",
                        "minecraft:dark_oak_planks", "minecraft:oxidized_cut_copper", "minecraft:light_blue_stained_glass_pane", "minecraft:dark_oak_door");
                case 1 -> new Style("minecraft:prismarine_bricks", "minecraft:prismarine", "minecraft:dark_prismarine", "minecraft:smooth_quartz",
                        "minecraft:birch_planks", "minecraft:dark_prismarine", "minecraft:glass_pane", "minecraft:birch_door");
                case 2 -> new Style("minecraft:smooth_sandstone", "minecraft:sandstone", "minecraft:cut_sandstone", "minecraft:dark_prismarine",
                        "minecraft:spruce_planks", "minecraft:weathered_cut_copper", "minecraft:light_blue_stained_glass_pane", "minecraft:spruce_door");
                default -> new Style("minecraft:polished_andesite", "minecraft:andesite", "minecraft:deepslate_tiles", "minecraft:polished_deepslate",
                        "minecraft:dark_oak_planks", "minecraft:deepslate_tiles", "minecraft:light_gray_stained_glass_pane", "minecraft:dark_oak_door");
            };
            case STORES -> new Style("minecraft:polished_andesite", "minecraft:andesite", "minecraft:stripped_dark_oak_log", "minecraft:smooth_stone",
                    "minecraft:spruce_planks", "minecraft:exposed_cut_copper", "minecraft:glass_pane", "minecraft:spruce_door");
            case HOMES, GARDENS -> switch (random.nextInt(3)) {
                case 0 -> new Style("minecraft:stone_bricks", "minecraft:cracked_stone_bricks", "minecraft:stripped_spruce_log", "minecraft:spruce_planks",
                        "minecraft:spruce_planks", "minecraft:weathered_cut_copper", "minecraft:glass_pane", "minecraft:spruce_door");
                case 1 -> new Style("minecraft:mud_bricks", "minecraft:packed_mud", "minecraft:stripped_oak_log", "minecraft:oak_planks",
                        "minecraft:oak_planks", "minecraft:weathered_cut_copper", "minecraft:glass_pane", "minecraft:oak_door");
                default -> new Style("minecraft:bricks", "minecraft:mossy_stone_bricks", "minecraft:stripped_dark_oak_log", "minecraft:dark_oak_planks",
                        "minecraft:spruce_planks", "minecraft:exposed_cut_copper", "minecraft:glass_pane", "minecraft:dark_oak_door");
            };
            case WORKS -> new Style("minecraft:deepslate_bricks", "minecraft:cracked_deepslate_bricks", "minecraft:polished_basalt", "minecraft:oxidized_cut_copper",
                    "minecraft:polished_andesite", "minecraft:deepslate_tiles", "minecraft:iron_bars", "minecraft:iron_door");
        };
    }

    /** A door in a wall cell of an upper storey, out the way it faces. */
    record Opening(int storey, int p, int q, Dir out) {
    }

    static final class Building implements DomeCity.Piece {
        final Plan plan;
        final Rect rect;
        final Dir front;
        final int floors;
        final Quarter quarter;
        Kind kind;
        final long seed;
        /** What the story uses it for (depot, clinic, archive...), or null for an ordinary building. */
        String role;
        boolean loot;
        /** Doors in the walls of upper storeys, out onto the walkways. */
        final List<Opening> openings = new ArrayList<>();

        Building(Plan plan, Rect rect, Dir front, int floors, Quarter quarter, Kind kind, long seed) {
            this.plan = plan;
            this.rect = rect;
            this.front = front;
            this.floors = floors;
            this.quarter = quarter;
            this.kind = kind;
            this.seed = seed;
        }

        @Override
        public Rect bounds() {
            return rect.grow(1);
        }

        int[] centre() {
            return new int[]{(rect.p0() + rect.p1()) / 2, (rect.q0() + rect.q1()) / 2};
        }

        int top() {
            return plan.street + floors * DomeCity.STOREY;
        }

        /** The cell of the front wall the door is in. */
        int[] door() {
            int[] c = centre();
            return switch (front) {
                case OUT -> new int[]{rect.p1(), c[1]};
                case IN -> new int[]{rect.p0(), c[1]};
                case SIDE -> new int[]{c[0], rect.q1()};
                case BACK -> new int[]{c[0], rect.q0()};
            };
        }

        @Override
        public void draw(Painter g) {
            SplittableRandom random = new SplittableRandom(seed);
            Style style = styleOf(quarter, kind, random);
            switch (kind) {
                case YARD -> DomeCityRooms.yard(this, g);
                case GREENHOUSE -> DomeCityRooms.greenhouse(this, g, random);
                default -> {
                    shell(g, style, random);
                    for (int storey = 0; storey < floors; storey++) {
                        DomeCityRooms.furnish(this, g, storey, random);
                    }
                    ladder(g);
                }
            }
        }

        boolean isWall(int p, int q) {
            return p == rect.p0() || p == rect.p1() || q == rect.q0() || q == rect.q1();
        }

        boolean isCorner(int p, int q) {
            return (p == rect.p0() || p == rect.p1()) && (q == rect.q0() || q == rect.q1());
        }

        /** The ladder's cell: inside the back corner on the left of the door, against the back wall. */
        int[] ladder() {
            return switch (front) {
                case OUT -> new int[]{rect.p0() + 1, rect.q0() + 1};
                case IN -> new int[]{rect.p1() - 1, rect.q1() - 1};
                case SIDE -> new int[]{rect.p1() - 1, rect.q0() + 1};
                case BACK -> new int[]{rect.p0() + 1, rect.q1() - 1};
            };
        }

        /** Walls, floors, windows, the door and the roof. */
        private void shell(Painter g, Style style, SplittableRandom random) {
            int street = plan.street;
            int top = top();
            int[] door = door();
            int[] ladder = ladder();
            double wear = quarter == Quarter.CIVIC ? 0.06 : 0.12;
            boolean pane = style.window().endsWith("_pane") || style.window().endsWith("iron_bars");
            for (int p = rect.p0(); p <= rect.p1(); p++) {
                for (int q = rect.q0(); q <= rect.q1(); q++) {
                    boolean wall = isWall(p, q);
                    for (int storey = 0; storey <= floors; storey++) {
                        int fy = street + storey * DomeCity.STOREY;
                        boolean hole = storey > 0 && storey < floors && p == ladder[0] && q == ladder[1];
                        if (!wall && !hole) {
                            g.put(p, fy, q, storey == floors ? style.roof() : style.floor());
                        }
                    }
                    if (!wall) {
                        continue;
                    }
                    for (int y = street; y <= top; y++) {
                        g.put(p, y, q, wallBlock(style, p, q, y, wear));
                    }
                    if (!isCorner(p, q)) {
                        g.put(p, top + 1, q, style.trim());
                        for (int storey = 0; storey < floors; storey++) {
                            int fy = street + storey * DomeCity.STOREY;
                            if (window(p, q, door) && !nearOpening(p, q, storey)) {
                                for (int y = fy + 2; y <= fy + 3; y++) {
                                    boolean broken = storey > 0 && DomeCityGround.hash(p * 7 + y, q, (int) seed) % 100 < 14;
                                    g.put(p, y, q, broken ? "minecraft:air" : pane ? paneState(style.window(), p, q) : style.window());
                                }
                            }
                        }
                    } else {
                        g.put(p, top + 1, q, style.pillar());
                    }
                }
            }
            // The door, and on the civic row a second one to the ring road behind.
            putDoor(g, style, door, front);
            if (quarter == Quarter.CIVIC) {
                int[] back = backDoor();
                putDoor(g, style, back, front.opposite());
            }
            for (Opening opening : openings) {
                putDoor(g, style, new int[]{opening.p(), opening.q()}, opening.out(), street + opening.storey() * DomeCity.STOREY);
            }
        }

        /** The ladder up through the floors, drawn after the rooms so no lamp or light a room hangs takes a rung. */
        private void ladder(Painter g) {
            int[] ladder = ladder();
            for (int y = plan.street + 1; y < plan.street + 1 + (floors - 1) * DomeCity.STOREY + 1 && floors > 1; y++) {
                g.put(ladder[0], y, ladder[1], "minecraft:ladder[facing=" + g.face(ladderFacing()) + "]");
            }
        }

        /** Whether a wall cell is beside one of the storey's walkway doors, where no window goes. */
        boolean nearOpening(int p, int q, int storey) {
            for (Opening opening : openings) {
                if (opening.storey() == storey && Math.abs(p - opening.p()) + Math.abs(q - opening.q()) <= 1) {
                    return true;
                }
            }
            return false;
        }

        int[] backDoor() {
            int[] c = centre();
            return switch (front) {
                case OUT -> new int[]{rect.p0(), c[1]};
                case IN -> new int[]{rect.p1(), c[1]};
                case SIDE -> new int[]{c[0], rect.q0()};
                case BACK -> new int[]{c[0], rect.q1()};
            };
        }

        /** The ladder hangs on the back wall, facing the door. */
        Dir ladderFacing() {
            return front;
        }

        private void putDoor(Painter g, Style style, int[] at, Dir facing) {
            putDoor(g, style, at, facing, plan.street);
        }

        private void putDoor(Painter g, Style style, int[] at, Dir facing, int floor) {
            String hinge = "left";
            g.put(at[0], floor, at[1], style.floor());
            g.put(at[0], floor + 1, at[1], style.door() + "[facing=" + g.face(facing.opposite()) + ",half=lower,hinge=" + hinge + ",open=false]");
            g.put(at[0], floor + 2, at[1], style.door() + "[facing=" + g.face(facing.opposite()) + ",half=upper,hinge=" + hinge + ",open=false]");
            if (style.door().endsWith("iron_door")) {
                // An iron door only opens on a signal: a plate either side opens it for whoever walks up to it.
                g.put(at[0] + facing.dp, floor + 1, at[1] + facing.dq, "minecraft:heavy_weighted_pressure_plate[power=0]");
                g.put(at[0] - facing.dp, floor + 1, at[1] - facing.dq, "minecraft:heavy_weighted_pressure_plate[power=0]");
            }
        }

        /**
         * Whether a wall cell has windows in it, on every storey, or is beside a walkway door on any: the rooms hang
         * nothing on either.
         */
        boolean isWindow(int p, int q) {
            if (!isWall(p, q)) {
                return false;
            }
            for (Opening opening : openings) {
                if (Math.abs(p - opening.p()) + Math.abs(q - opening.q()) <= 1) {
                    return true;
                }
            }
            return window(p, q, door());
        }

        private boolean window(int p, int q, int[] door) {
            if (isCorner(p, q)) {
                return false;
            }
            boolean alongQ = p == rect.p0() || p == rect.p1();
            int along = alongQ ? q - rect.q0() : p - rect.p0();
            int length = alongQ ? rect.depth() : rect.width();
            if (along <= 1 || along >= length - 2) {
                return false;
            }
            int[] back = backDoor();
            if ((Math.abs(p - door[0]) + Math.abs(q - door[1]) <= 1) || (quarter == Quarter.CIVIC && Math.abs(p - back[0]) + Math.abs(q - back[1]) <= 1)) {
                return false;
            }
            int[] ladder = ladder();
            if (Math.abs(p - ladder[0]) <= 1 && Math.abs(q - ladder[1]) <= 1) {
                return false;
            }
            return along % 3 != 0;
        }

        private String paneState(String window, int p, int q) {
            boolean alongQ = p == rect.p0() || p == rect.p1();
            Dir a = alongQ ? Dir.SIDE : Dir.OUT;
            Dir b = a.opposite();
            String[] faces = {"north", "east", "south", "west"};
            StringBuilder state = new StringBuilder(window).append('[');
            for (int i = 0; i < 4; i++) {
                String face = faces[i];
                boolean on = face.equals(plan.frame.face(a)) || face.equals(plan.frame.face(b));
                state.append(face).append('=').append(on).append(i < 3 ? "," : "");
            }
            return state.append(']').toString();
        }

        private String wallBlock(Style style, int p, int q, int y, double wear) {
            if (isCorner(p, q)) {
                return style.pillar();
            }
            int h = DomeCityGround.hash(p + y * 31, q, (int) seed) % 1000;
            boolean course = (y - plan.street) % DomeCity.STOREY == 0 && y > plan.street;
            if (course) {
                return style.trim();
            }
            if (y == plan.street + 1 && h < 300 && quarter != Quarter.CIVIC) {
                return style.worn();
            }
            return h < wear * 1000 ? style.worn() : style.wall();
        }
    }
}
