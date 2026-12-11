package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertTrue;

import org.junit.jupiter.api.Test;

class WheelKeysTest {

    @Test
    void everyOrderHasItsOwnBitAndItsKey() {
        assertEquals(6, WheelKeys.ORDERS.size());
        assertEquals(WheelKeys.ORDERS.size(), WheelKeys.GLFW.size());
        int all = 0;
        for (String order : WheelKeys.ORDERS) {
            assertEquals(0, all & WheelKeys.bit(order), order + " shares a bit");
            all |= WheelKeys.bit(order);
            assertEquals(2, HelmConstants.frequency(order).length, order + " has no helm frequency");
            assertEquals(order, WheelKeys.orderOf(WheelKeys.GLFW.get(order)));
        }
    }

    @Test
    void theKeysAreWsAdAndSpaceAndShift() {
        assertEquals("AHEAD", WheelKeys.orderOf(87));
        assertEquals("ASTERN", WheelKeys.orderOf(83));
        assertEquals("PORT", WheelKeys.orderOf(65));
        assertEquals("STBD", WheelKeys.orderOf(68));
        assertEquals("RISE", WheelKeys.orderOf(32));
        assertEquals("DIVE", WheelKeys.orderOf(340));
        assertNull(WheelKeys.orderOf(81));
    }

    @Test
    void aMaskHoldsExactlyTheOrdersSet() {
        int mask = WheelKeys.bit("AHEAD") | WheelKeys.bit("DIVE");
        assertTrue(WheelKeys.held(mask, "AHEAD"));
        assertTrue(WheelKeys.held(mask, "DIVE"));
        assertFalse(WheelKeys.held(mask, "PORT"));
        assertFalse(WheelKeys.held(WheelKeys.RELEASE, "AHEAD"), "a released wheel holds nothing");
    }

    @Test
    void thePortAndStarboardKeysSteerAndCancelEachOther() {
        assertEquals(-1, WheelKeys.steer(WheelKeys.bit("PORT")));
        assertEquals(1, WheelKeys.steer(WheelKeys.bit("STBD")));
        assertEquals(0, WheelKeys.steer(WheelKeys.bit("PORT") | WheelKeys.bit("STBD")));
        assertEquals(0, WheelKeys.steer(WheelKeys.bit("AHEAD")));
        assertEquals(0, WheelKeys.steer(WheelKeys.RELEASE));
    }

    @Test
    void starboardTurnsTheWheelClockwiseAndPortAntiClockwise() {
        assertTrue(WheelKeys.targetAngle(1) < 0);
        assertTrue(WheelKeys.targetAngle(-1) > 0);
        assertEquals(0.0, WheelKeys.targetAngle(0));
    }

    @Test
    void theWheelTurnsAtItsRateAndStopsOnTheTarget() {
        assertEquals(-WheelKeys.TURN_RATE * 0.1, WheelKeys.approach(0, -WheelKeys.FULL_LOCK, 0.1), 1e-9);
        assertEquals(-WheelKeys.FULL_LOCK, WheelKeys.approach(-WheelKeys.FULL_LOCK + 1, -WheelKeys.FULL_LOCK, 1.0));
        assertEquals(0.0, WheelKeys.approach(5.0, 0.0, 1.0));
        double angle = 0;
        for (int frame = 0; frame < 120; frame++) {
            angle = WheelKeys.approach(angle, WheelKeys.targetAngle(1), 1.0 / 60);
        }
        assertEquals(-WheelKeys.FULL_LOCK, angle, 1e-9);
    }
}
