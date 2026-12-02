package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertEquals;

import java.util.Optional;
import net.minecraft.core.BlockPos;
import org.junit.jupiter.api.Test;

class StartLogTest {
    private static final String PREFIX = "The nearest dome lies to the ";
    private static final String SUFFIX = ", a long way out.";

    private static String line(int dx, int dz) {
        return StartLog.domeLine(Optional.of(new BlockPos(1000 + dx, -100, 2000 + dz)), 1000.5, 2000.5);
    }

    private static void assertPoint(String expected, int dx, int dz) {
        assertEquals(PREFIX + expected + SUFFIX, line(dx, dz), "toward " + dx + ", " + dz);
    }

    @Test
    void theEightPointsFollowMinecraftsAxes() {
        assertPoint("north", 0, -300);
        assertPoint("north-east", 300, -300);
        assertPoint("east", 300, 0);
        assertPoint("south-east", 300, 300);
        assertPoint("south", 0, 300);
        assertPoint("south-west", -300, 300);
        assertPoint("west", -300, 0);
        assertPoint("north-west", -300, -300);
    }

    @Test
    void theBoundariesBetweenOctantsSitAtTwentyTwoAndAHalfDegrees() {
        assertPoint("north", 38, -100);
        assertPoint("north-east", 42, -100);
        assertPoint("north-east", 100, -42);
        assertPoint("east", 100, -38);
        assertPoint("east", 100, 38);
        assertPoint("south-east", 100, 42);
        assertPoint("south-east", 42, 100);
        assertPoint("south", 38, 100);
        assertPoint("south", -38, 100);
        assertPoint("south-west", -42, 100);
        assertPoint("south-west", -100, 42);
        assertPoint("west", -100, 38);
        assertPoint("west", -100, -38);
        assertPoint("north-west", -100, -42);
        assertPoint("north-west", -42, -100);
        assertPoint("north", -38, -100);
    }

    @Test
    void withoutAnAirlockTheLineIsTheCompassOnlyWording() {
        assertEquals("The nearest dome is a long way out.", StartLog.domeLine(Optional.empty(), 0.5, 0.5));
    }

    @Test
    void anAirlockOnTheStartGivesNoDirectionEither() {
        assertEquals(StartLog.FALLBACK, StartLog.domeLine(Optional.of(new BlockPos(7, -100, 7)), 7.5, 7.5));
    }

    @Test
    void theLineCarriesOnlyCharactersAMacroCanPutInABookPage() {
        for (int[] d : new int[][]{{300, -300}, {-300, 0}, {0, 300}}) {
            assertEquals("", line(d[0], d[1]).replaceAll("[A-Za-z .,-]", ""));
        }
    }
}
