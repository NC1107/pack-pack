package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import org.junit.jupiter.api.Test;

class ReturnWindowTest {
    @Test
    void aPlayerInTheHullOfTheLoadedShipIsTiedToItWhileTheWindowLasts() {
        assertTrue(ReturnWindow.tie(0, true, true, false));
        assertTrue(ReturnWindow.tie(ReturnWindow.MAX_AGE_TICKS, true, true, false));
        assertFalse(ReturnWindow.tie(ReturnWindow.MAX_AGE_TICKS + 1, true, true, false), "a client slower than Sable waits is on its own");
        assertFalse(ReturnWindow.tie(-1, true, true, false), "a clock that ran backwards ties nobody");
        assertEquals(160, ReturnWindow.MAX_AGE_TICKS);
    }

    @Test
    void nobodyIsTiedToAShipThatIsNotThereOrThatTheyAreNotIn() {
        assertFalse(ReturnWindow.tie(5, false, true, false), "the ship has not loaded yet: Sable's own freeze holds the player");
        assertFalse(ReturnWindow.tie(5, true, false, false), "a swimmer who left the hull is not dragged along");
    }

    @Test
    void aPlayerSableAlreadyTracksIsLeftToSable() {
        assertFalse(ReturnWindow.tie(5, true, true, true));
    }

    @Test
    void onlyDiverPressureIsHeldOffAndOnlyWhileTheWindowLasts() {
        assertTrue(ReturnWindow.holdsOffPressure(0, true));
        assertTrue(ReturnWindow.holdsOffPressure(ReturnWindow.MAX_AGE_TICKS, true));
        assertFalse(ReturnWindow.holdsOffPressure(ReturnWindow.MAX_AGE_TICKS + 1, true));
        assertFalse(ReturnWindow.holdsOffPressure(-1, true));
        assertFalse(ReturnWindow.holdsOffPressure(5, false), "drowning, mobs and falls still count");
    }
}
