package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertTrue;

import dev.nc1107.packpack.DomeCityBuildings.Building;
import java.util.ArrayDeque;
import java.util.Deque;
import java.util.HashSet;
import java.util.List;
import java.util.Set;
import java.util.regex.Pattern;
import java.util.stream.Stream;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.MethodSource;

class DomeCityYardFurnitureTest {

    private static final Pattern LIGHT = Pattern.compile("lantern|candle|torch|lamp");
    private static final int[][] STEPS = {{1, 0, 0}, {-1, 0, 0}, {0, 1, 0}, {0, -1, 0}, {0, 0, 1}, {0, 0, -1}};

    static Stream<String> domes() {
        return DomeCityPreview.sites().keySet().stream().sorted();
    }

    private static boolean air(String state) {
        return state == null || state.equals("minecraft:air") || state.startsWith("minecraft:light[");
    }

    private record Yard(DomeCity.Plan plan, DomeCity.Canvas canvas, Building building) {
        String at(int x, int y, int z) {
            return canvas.get(x, y, z);
        }
    }

    private static Yard yard(String dome) {
        DomeCity.Plan plan = DomeCity.plan(DomeCityPreview.sites().get(dome));
        DomeCity.Canvas canvas = DomeCity.wholeDome(plan.site);
        plan.draw(canvas);
        Building b = plan.buildings.stream().filter(x -> "yard".equals(x.role)).findFirst().orElseThrow();
        return new Yard(plan, canvas, b);
    }

    private record Cell(int x, int y, int z) {
        Cell step(int[] by) {
            return new Cell(x + by[0], y + by[1], z + by[2]);
        }
    }

    @ParameterizedTest
    @MethodSource("domes")
    void theYardIsFurnishedWithTwoLightsAndNothingFloating(String dome) {
        Yard yard = yard(dome);
        DomeCity.Plan plan = yard.plan();
        Building b = yard.building();
        int s = plan.street;
        int pieces = 0;
        Set<String> kinds = new HashSet<>();
        Set<Integer> lightHeights = new HashSet<>();
        Set<Cell> placed = new HashSet<>();
        for (int p = b.rect.p0(); p <= b.rect.p1(); p++) {
            for (int q = b.rect.q0(); q <= b.rect.q1(); q++) {
                int x = plan.frame.x(p, q);
                int z = plan.frame.z(p, q);
                for (int y = s + 1; y <= s + 6; y++) {
                    String state = yard.at(x, y, z);
                    if (air(state)) {
                        continue;
                    }
                    placed.add(new Cell(x, y, z));
                    String id = state.split("\\[")[0];
                    if (!id.startsWith("minecraft:")) {
                        pieces++;
                        kinds.add(id);
                    }
                    if (LIGHT.matcher(id).find()) {
                        lightHeights.add(y - s);
                    }
                }
            }
        }
        assertTrue(pieces >= 8 && kinds.size() >= 4, dome + ": the yard has " + pieces + " pieces of " + kinds);
        assertTrue(lightHeights.size() >= 2, dome + ": the yard's lights are all at heights " + lightHeights);

        Set<Cell> reached = new HashSet<>();
        Deque<Cell> queue = new ArrayDeque<>();
        for (Cell c : placed) {
            if (c.y() == s + 1) {
                reached.add(c);
                queue.add(c);
            }
        }
        while (!queue.isEmpty()) {
            Cell c = queue.poll();
            for (int[] step : STEPS) {
                Cell n = c.step(step);
                if (placed.contains(n) && reached.add(n)) {
                    queue.add(n);
                }
            }
        }
        List<String> floating = placed.stream().filter(c -> !reached.contains(c)).map(c -> yard.at(c.x(), c.y(), c.z()) + "@y" + (c.y() - s)).toList();
        assertTrue(floating.isEmpty(), dome + ": " + floating + " hang in the air in the yard");
    }

    @ParameterizedTest
    @MethodSource("domes")
    void theYardKeepsItsMiddleLaneOpen(String dome) {
        Yard yard = yard(dome);
        Building b = yard.building();
        int[] door = b.door();
        int open = 0;
        for (int step = 1; step < 8; step++) {
            int p = door[0] - b.front.dp * step;
            int q = door[1] - b.front.dq * step;
            int x = yard.plan().frame.x(p, q);
            int z = yard.plan().frame.z(p, q);
            if (air(yard.at(x, yard.plan().street + 1, z)) && air(yard.at(x, yard.plan().street + 2, z))) {
                open++;
            }
        }
        assertTrue(open == 7, dome + ": only " + open + " of 7 cells in from the yard's door are clear");
    }
}
