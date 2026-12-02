package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertArrayEquals;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.util.List;
import java.util.Map;
import org.junit.jupiter.api.Test;

class LeadingEndTest {
    private static final HelmLaws.Governor GOV = HelmLaws.Governor.load();
    /** The plot's hull runs x 0..25, so its bow face is at 26 and its stern face at 0. */
    private static final int PLOT_MIN_X = 0;
    private static final int PLOT_MAX_X = 25;
    /** The ship's centre of mass is at world x 100 and its plot x 13, bow to the east. */
    private static final double COM_X = 100;
    private static final double COM_PLOT_X = 13;
    private static final double[] EAST = {1, 0};
    private static final double[] WEST = {-1, 0};

    private static double worldX(double plotX) {
        return COM_X + plotX - COM_PLOT_X;
    }

    @Test
    void theBowLeadsWhileGoingAheadAtRestAndSideways() {
        LeadingEnd ahead = LeadingEnd.of(EAST, 1, 0, PLOT_MIN_X, PLOT_MAX_X);
        assertTrue(ahead.bow());
        assertEquals(26, ahead.plotX());
        assertTrue(LeadingEnd.of(new double[]{0, 0}, 1, 0, PLOT_MIN_X, PLOT_MAX_X).bow(), "no direction at all is read by the bow");
        assertTrue(LeadingEnd.of(new double[]{0, 1}, 1, 0, PLOT_MIN_X, PLOT_MAX_X).bow(), "drifting sideways is read by the bow");
    }

    @Test
    void aShipTooSlowToReadItsDriftIsReadByTheWayTheDrivePushesIt() {
        double min = 0.3;
        assertArrayEquals(new double[]{-1, 0}, LeadingEnd.travel(-2.0, 0, 1, 0, min, 1), 1e-9, "moving: the velocity, whatever the order");
        assertArrayEquals(new double[]{1, 0}, LeadingEnd.travel(0.1, 0, 1, 0, min, 0), 1e-9, "at rest with no order: the bow's way");
        assertArrayEquals(new double[]{1, 0}, LeadingEnd.travel(0.1, 0, 1, 0, min, 1), 1e-9, "ahead: the bow's way");
        assertArrayEquals(new double[]{-1, 0}, LeadingEnd.travel(0.07, 0, 1, 0, min, -1), 1e-9,
                "astern at a crawl: the stern's way, so a sub backing onto a wall keeps looking at it");
        assertArrayEquals(new double[]{0, 1}, LeadingEnd.travel(0, 0, 0, -1, min, -1), 1e-9, "a bow to the north backs to the south");
        assertArrayEquals(new double[]{0, 0}, LeadingEnd.travel(0, 0, 0, 0, min, 1), 1e-9);
    }

    @Test
    void theSternLeadsWhileBackingAndAFacingOtherThanEastDoesNotMatter() {
        LeadingEnd astern = LeadingEnd.of(WEST, 1, 0, PLOT_MIN_X, PLOT_MAX_X);
        assertFalse(astern.bow());
        assertEquals(0, astern.plotX());
        assertFalse(LeadingEnd.of(new double[]{0, -1}, 0, 1, PLOT_MIN_X, PLOT_MAX_X).bow(), "bow to the south, going north");
        assertTrue(LeadingEnd.of(new double[]{0, 1}, 0, 1, PLOT_MIN_X, PLOT_MAX_X).bow(), "bow to the south, going south");
    }

    @Test
    void aWallBehindTheSternIsSeenBeforeContactWhenBackingButNotFromTheBow() {
        TerrainProbe.Column wall = column((x, y, z) -> x <= 82);
        double reach = GOV.bumperReach();
        LeadingEnd end = LeadingEnd.of(WEST, 1, 0, PLOT_MIN_X, PLOT_MAX_X);

        TerrainProbe.Hit fromStern = TerrainProbe.rayDistance(wall, worldX(end.plotX()), -8, 0, WEST[0], WEST[1], reach + 1);
        assertTrue(fromStern.blocked());
        assertEquals(4.0, fromStern.distance(), 0.5, "the wall face at x 83 is four blocks behind the stern face at 87");
        TerrainProbe.Hit fromBow = TerrainProbe.rayDistance(wall, worldX(PLOT_MAX_X + 1), -8, 0, WEST[0], WEST[1], reach + 1);
        assertFalse(fromBow.blocked(), "the bow's ray would have to cross the whole hull first");

        Map<String, Double> walls = Map.of("centre", fromStern.distance());
        HelmLaws.Input input = new HelmLaws.Input(-8, List.of(), walls, false, 5.0);
        assertEquals("wall", HelmLaws.decide(GOV, input).reason());
        assertNull(HelmLaws.decide(GOV, new HelmLaws.Input(-8, List.of(), Map.of(), false, 5.0)).reason());
    }

    @Test
    void aRidgeBehindTheSternIsSeenByTheLookAheadFromTheSternEnd() {
        TerrainProbe.Column ridge = column((x, y, z) -> y <= (x <= 60 ? 30 : -13));
        double look = GOV.lookahead();
        int steps = (int) Math.floor(look / GOV.step() + 1e-9);
        double[] distances = new double[steps];
        for (int i = 0; i < steps; i++) {
            distances[i] = (i + 1) * GOV.step();
        }
        LeadingEnd end = LeadingEnd.of(WEST, 1, 0, PLOT_MIN_X, PLOT_MAX_X);

        double[] fromStern = TerrainProbe.surfaceProfile(ridge, worldX(end.plotX()), 0, WEST[0], WEST[1], distances, GOV.columns(), 11, 200, -64, 200);
        double[] fromBow = TerrainProbe.surfaceProfile(ridge, worldX(PLOT_MAX_X + 1), 0, WEST[0], WEST[1], distances, GOV.columns(), 11, 200, -64, 200);

        assertEquals("rising_ground", HelmLaws.decide(GOV, input(distances, fromStern)).reason(), "the climb is seen in time");
        assertNull(HelmLaws.decide(GOV, input(distances, fromBow)).reason(), "from the bow the look-ahead ends before the ridge");
    }

    private static HelmLaws.Input input(double[] distances, double[] surfaces) {
        List<double[]> samples = new java.util.ArrayList<>();
        for (int i = 0; i < distances.length; i++) {
            samples.add(new double[]{distances[i], surfaces[i]});
        }
        return new HelmLaws.Input(-8, samples, Map.of(), false, 5.0);
    }

    private interface Solid {
        boolean at(int x, int y, int z);
    }

    private static TerrainProbe.Column column(Solid solid) {
        return new TerrainProbe.Column() {
            @Override
            public boolean loaded(int x, int z) {
                return true;
            }

            @Override
            public boolean solid(int x, int y, int z) {
                return solid.at(x, y, z);
            }
        };
    }
}
