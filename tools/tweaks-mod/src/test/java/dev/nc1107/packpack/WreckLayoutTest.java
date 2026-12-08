package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import org.junit.jupiter.api.Test;

class WreckLayoutTest {
    private static final int REST = WreckLayout.REST;

    /** A hull bottom one block into the floor and a plate on it, along x from 0 to length - 1. */
    private static List<WreckLayout.Cell> keel(int length) {
        List<WreckLayout.Cell> cells = new ArrayList<>();
        for (int x = 0; x < length; x++) {
            cells.add(new WreckLayout.Cell(x, REST - 1, 0));
            cells.add(new WreckLayout.Cell(x, REST, 0));
        }
        return cells;
    }

    private static int worldY(WreckLayout.Plan plan, List<WreckLayout.Cell> cells, int index) {
        return plan.blocks().entrySet().stream().filter(e -> e.getValue() == index).findFirst().orElseThrow().getKey().y();
    }

    @Test
    void onAFlatFloorTheBottomRowReplacesTheFloorTopAndNothingIsFilled() {
        List<WreckLayout.Cell> cells = keel(6);
        WreckLayout.Plan plan = WreckLayout.plan(cells, 100, 50, (x, z) -> -14, -1);
        for (Map.Entry<WreckLayout.Cell, Integer> e : plan.blocks().entrySet()) {
            int y = cells.get(e.getValue()).y();
            assertEquals(y == REST ? -13 : -14, e.getKey().y());
            assertTrue(e.getKey().x() >= 100 && e.getKey().z() == 50);
        }
        assertTrue(plan.fills().isEmpty());
    }

    @Test
    void onASlopeTheHullFollowsTheFloorAndNeverHangsOverWater() {
        List<WreckLayout.Cell> cells = keel(20);
        WreckLayout.Floor slope = (x, z) -> x / 2;
        WreckLayout.Plan plan = WreckLayout.plan(cells, 0, 0, slope, -1);
        int previous = Integer.MIN_VALUE;
        for (int x = 0; x < 20; x++) {
            int bottom = worldY(plan, cells, 2 * x);
            assertTrue(bottom >= previous, "the hull climbs with the slope");
            assertTrue(Math.abs(bottom - slope.top(x, 0)) <= 1, "column " + x + " stays on its floor");
            for (int y = slope.top(x, 0) + 1; y < bottom; y++) {
                assertTrue(plan.fills().containsKey(new WreckLayout.Cell(x, y, 0)), "the gap under column " + x + " is filled");
            }
            previous = bottom;
        }
    }

    @Test
    void aOneColumnSpikeIsSmoothedOverAndTheGapsBesideItAreFilledWithTheFloor() {
        List<WreckLayout.Cell> cells = keel(9);
        WreckLayout.Plan plan = WreckLayout.plan(cells, 0, 0, (x, z) -> x == 4 ? 10 : 0, -1);
        int spike = worldY(plan, cells, 8);
        assertTrue(spike < 10, "the hull is pressed into the spike, not lifted onto it");
        for (Map.Entry<WreckLayout.Cell, WreckLayout.Cell> fill : plan.fills().entrySet()) {
            assertEquals(0, fill.getValue().y());
            assertEquals(fill.getKey().x(), fill.getValue().x());
        }
    }

    @Test
    void separatePiecesLieOnTheirOwnFloorsAndTheBarrelOnItsOwnColumn() {
        List<WreckLayout.Cell> cells = new ArrayList<>(keel(3));
        cells.add(new WreckLayout.Cell(10, REST, 0));
        cells.add(new WreckLayout.Cell(3, REST, 0));
        int barrel = cells.size() - 1;
        WreckLayout.Floor floor = (x, z) -> x >= 3 ? (x == 3 ? 7 : 20) : 0;
        WreckLayout.Plan plan = WreckLayout.plan(cells, 0, 0, floor, barrel);
        assertEquals(21, worldY(plan, cells, 6), "a loose plate stands on its own floor");
        assertEquals(8, worldY(plan, cells, barrel), "the barrel stands on its column's floor");
        assertTrue(worldY(plan, cells, 1) < 7, "the hull keeps to its own piece's floor");
    }

    @Test
    void cellsAboveTheFloorLayerAreNotPropped() {
        List<WreckLayout.Cell> cells = List.of(new WreckLayout.Cell(0, REST - 1, 0), new WreckLayout.Cell(1, REST + 3, 0),
                new WreckLayout.Cell(1, REST - 1, 0));
        WreckLayout.Plan plan = WreckLayout.plan(cells, 0, 0, (x, z) -> x == 1 ? -5 : 5, -1);
        assertTrue(plan.fills().keySet().stream().allMatch(c -> c.x() == 1 && c.y() < worldY(plan, cells, 2)));
    }

    /** A reef: sand at 0, a coral block at 4 on every column with water and fans between, so its top is 4. */
    private static final WreckLayout.Floor REEF = new WreckLayout.Floor() {
        @Override
        public int top(int x, int z) {
            return x % 2 == 0 ? 4 : 0;
        }

        @Override
        public boolean solid(int x, int y, int z) {
            return y <= 0 || (x % 2 == 0 && y == 4);
        }
    };

    @Test
    void aHullPressedIntoAReefIsFilledDownToTheSandUnderIt() {
        List<WreckLayout.Cell> cells = keel(8);
        WreckLayout.Plan plan = WreckLayout.plan(cells, 0, 0, REEF, -1);
        for (int x = 0; x < 8; x++) {
            int bottom = worldY(plan, cells, 2 * x);
            int y = bottom - 1;
            while (y > 0 && !REEF.solid(x, y, 0)) {
                assertTrue(plan.fills().containsKey(new WreckLayout.Cell(x, y, 0)), "the hollow at " + x + ", " + y + " is filled");
                y--;
            }
        }
    }

    @Test
    void aHullOverAHoleWithNoGroundNearIsNotPropped() {
        WreckLayout.Floor hole = new WreckLayout.Floor() {
            @Override
            public int top(int x, int z) {
                return 0;
            }

            @Override
            public boolean solid(int x, int y, int z) {
                return y == 0 && x != 1;
            }
        };
        WreckLayout.Plan plan = WreckLayout.plan(keel(3), 0, 0, hole, -1);
        assertTrue(plan.fills().keySet().stream().noneMatch(c -> c.x() == 1));
    }
}
