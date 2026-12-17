package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertTrue;

import dev.nc1107.packpack.DomeCityBuildings.Building;
import dev.nc1107.packpack.DomeCityBuildings.Kind;
import java.util.ArrayList;
import java.util.List;
import java.util.stream.Stream;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.MethodSource;

class DomeCityArchiveFurnitureTest {

    static Stream<String> domes() {
        return DomeCityPreview.sites().keySet().stream().sorted();
    }

    private static List<String> inside(DomeCity.Plan plan, DomeCity.Canvas canvas, Building b) {
        List<String> states = new ArrayList<>();
        for (int p = b.rect.p0() + 1; p < b.rect.p1(); p++) {
            for (int q = b.rect.q0() + 1; q < b.rect.q1(); q++) {
                for (int y = plan.street + 1; y < b.top(); y++) {
                    String state = canvas.get(plan.frame.x(p, q), y, plan.frame.z(p, q));
                    if (state != null) {
                        states.add(state);
                    }
                }
            }
        }
        return states;
    }

    private static long count(List<String> states, String... needles) {
        return states.stream().filter(s -> {
            for (String needle : needles) {
                if (s.contains(needle)) {
                    return true;
                }
            }
            return false;
        }).count();
    }

    /** The records hall is shelves, reading tables with seats and lamps, and the rooms are only warm, never floodlit. */
    @ParameterizedTest
    @MethodSource("domes")
    void everyArchiveIsAReadingRoomOfShelvesTablesSeatsAndLamps(String dome) {
        DomeCity.Plan plan = DomeCity.plan(DomeCityPreview.sites().get(dome));
        DomeCity.Canvas canvas = DomeCity.wholeDome(plan.site);
        plan.draw(canvas);
        List<Building> archives = plan.buildings.stream().filter(b -> b.kind == Kind.ARCHIVE).toList();
        assertTrue(!archives.isEmpty(), dome + " has no archive");
        for (Building b : archives) {
            List<String> states = inside(plan, canvas, b);
            long shelves = count(states, "bookshelf", "bookcase");
            long tables = count(states, "_table[");
            long seats = count(states, "_chair[");
            long lights = count(states, "steampunk_lamp", "tavern_lantern", "wall_lantern", "candle_holder");
            String what = dome + ": archive at " + b.rect + " has " + shelves + " shelves, " + tables + " tables, " + seats
                    + " seats, " + lights + " lights";
            assertTrue(shelves >= 8, what);
            assertTrue(tables >= 2, what);
            assertTrue(seats >= 2, what);
            assertTrue(lights >= 3, what);
            long amber = count(states, "light[level=");
            assertTrue(amber >= 2, what);
            assertTrue(states.stream().filter(s -> s.startsWith("minecraft:light[")).allMatch(s -> {
                int level = Integer.parseInt(s.replaceAll("\\D", ""));
                return level >= 7 && level <= 12;
            }), what + ": a light outside 7 to 12");
            assertTrue(states.stream().noneMatch(s -> s.contains("sea_lantern") || s.contains("glowstone") || s.contains("soul_")), what);
        }
    }

    /** The floor stays walkable: every open cell on a storey can be reached from the door. */
    @ParameterizedTest
    @MethodSource("domes")
    void everyArchiveCanBeWalked(String dome) {
        DomeCity.Plan plan = DomeCity.plan(DomeCityPreview.sites().get(dome));
        DomeCity.Canvas canvas = DomeCity.wholeDome(plan.site);
        plan.draw(canvas);
        for (Building b : plan.buildings) {
            if (b.kind != Kind.ARCHIVE) {
                continue;
            }
            int[] door = b.door();
            int[] start = {door[0] - b.front.dp, door[1] - b.front.dq};
            for (int storey = 0; storey < b.floors; storey++) {
                int y = plan.street + 1 + storey * DomeCity.STOREY;
                java.util.Set<Long> seen = new java.util.HashSet<>();
                java.util.ArrayDeque<int[]> queue = new java.util.ArrayDeque<>();
                queue.add(start);
                seen.add(start[0] * 4096L + start[1]);
                int open = 0;
                for (int p = b.rect.p0() + 1; p < b.rect.p1(); p++) {
                    for (int q = b.rect.q0() + 1; q < b.rect.q1(); q++) {
                        if (passable(plan, canvas, p, y, q)) {
                            open++;
                        }
                    }
                }
                int reached = 0;
                while (!queue.isEmpty()) {
                    int[] c = queue.poll();
                    reached++;
                    for (DomeCity.Dir dir : DomeCity.Dir.values()) {
                        int p = c[0] + dir.dp;
                        int q = c[1] + dir.dq;
                        if (p > b.rect.p0() && p < b.rect.p1() && q > b.rect.q0() && q < b.rect.q1()
                                && passable(plan, canvas, p, y, q) && seen.add(p * 4096L + q)) {
                            queue.add(new int[]{p, q});
                        }
                    }
                }
                final int storeyFinal = storey;
                assertTrue(reached == open, dome + ": archive " + b.rect + " storey " + storeyFinal + " reaches " + reached + " of " + open + " open cells");
            }
        }
    }

    private static boolean passable(DomeCity.Plan plan, DomeCity.Canvas canvas, int p, int y, int q) {
        String low = canvas.get(plan.frame.x(p, q), y, plan.frame.z(p, q));
        String high = canvas.get(plan.frame.x(p, q), y + 1, plan.frame.z(p, q));
        return open(low) && open(high);
    }

    private static boolean open(String state) {
        return state == null || state.equals("minecraft:air") || state.contains("carpet") || state.startsWith("minecraft:light[")
                || state.contains("ladder") || state.startsWith("dustydecorations:book_stack") || state.startsWith("dustydecorations:scattered")
                || state.startsWith("dustydecorations:books") || state.startsWith("minecraft:cobweb");
    }
}
