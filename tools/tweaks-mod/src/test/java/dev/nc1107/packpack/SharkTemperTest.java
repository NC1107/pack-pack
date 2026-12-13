package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import org.junit.jupiter.api.Test;

class SharkTemperTest {

    @Test
    void aPlayerInTheWaterWithinTheRadiusIsPrey() {
        assertTrue(SharkTemper.isPrey(true, false, 9.9 * 9.9));
        assertTrue(SharkTemper.isPrey(true, false, SharkTemper.HUNT_RADIUS * SharkTemper.HUNT_RADIUS));
    }

    @Test
    void aPlayerBeyondTheRadiusIsNot() {
        assertFalse(SharkTemper.isPrey(true, false, 10.1 * 10.1));
    }

    @Test
    void aPlayerOutOfTheWaterIsNot() {
        assertFalse(SharkTemper.isPrey(false, false, 4));
    }

    @Test
    void creativeAndSpectatorPlayersAreImmune() {
        assertFalse(SharkTemper.isPrey(true, true, 4));
    }

    @Test
    void aSharkNamedFriendIsAFriend() {
        assertTrue(SharkTemper.isFriend("friend"));
        assertFalse(SharkTemper.isFriend("Friend"));
        assertFalse(SharkTemper.isFriend(null));
    }
}
