package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import org.junit.jupiter.api.Test;

class DomeBerthTest {

    /** The reef seed's first dome: its door faces west, so the sub's bow points north. */
    private static final BlockPos DOOR = new BlockPos(567, WorldLayers.AIRLOCK_DOOR_Y, 114);

    @Test
    void theReefThatBlockedTheBerthIsInIt() {
        assertTrue(DomeBerth.within(DOOR, Direction.WEST, new BlockPos(563, -39, 111)));
        assertTrue(DomeBerth.within(DOOR, Direction.WEST, new BlockPos(563, -41, 122)));
    }

    @Test
    void theBoxRunsFromTheDoorOutToSeaAndBothWaysAlongTheBow() {
        BlockPos far = DOOR.west(WorldLayers.BERTH_FAR);
        assertTrue(DomeBerth.within(DOOR, Direction.WEST, far.north(WorldLayers.BERTH_FORE)));
        assertTrue(DomeBerth.within(DOOR, Direction.WEST, far.south(-WorldLayers.BERTH_AFT)));
        assertFalse(DomeBerth.within(DOOR, Direction.WEST, far.west()));
        assertFalse(DomeBerth.within(DOOR, Direction.WEST, far.north(WorldLayers.BERTH_FORE + 1)));
        assertFalse(DomeBerth.within(DOOR, Direction.WEST, DOOR.east(1 - WorldLayers.BERTH_NEAR)));
    }

    @Test
    void theSeaFloorUnderItIsLeftToWorldgen() {
        BlockPos out = DOOR.west(4);
        assertTrue(DomeBerth.within(DOOR, Direction.WEST, out.below(-WorldLayers.BERTH_BELOW)));
        assertFalse(DomeBerth.within(DOOR, Direction.WEST, out.below(1 - WorldLayers.BERTH_BELOW)));
        assertFalse(DomeBerth.within(DOOR, Direction.WEST, out.above(WorldLayers.BERTH_ABOVE + 1)));
    }
}
