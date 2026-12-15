package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import net.minecraft.core.Direction;
import org.junit.jupiter.api.Test;

class WinchRuleTest {
    @Test
    void theZoneIsTheBoxBeyondTheHullAlongTheFacingInEveryDirection() {
        for (Direction facing : Direction.values()) {
            double x = facing.getStepX();
            double y = facing.getStepY();
            double z = facing.getStepZ();
            assertTrue(WinchRule.inZone(facing, x * 5, y * 5, z * 5), facing + " reaches 5 blocks out");
            assertTrue(WinchRule.inZone(facing, x * WinchRule.FAR, y * WinchRule.FAR, z * WinchRule.FAR), facing + " reaches the far end");
            assertFalse(WinchRule.inZone(facing, x * (WinchRule.FAR + 0.1), y * (WinchRule.FAR + 0.1), z * (WinchRule.FAR + 0.1)), facing + " stops there");
            assertFalse(WinchRule.inZone(facing, x * 0.9, y * 0.9, z * 0.9), facing + " leaves the hull itself alone");
            assertFalse(WinchRule.inZone(facing, -x * 5, -y * 5, -z * 5), facing + " does not reel from behind");
        }
    }

    @Test
    void theZoneIsAsWideAsTheRadiusAcrossTheFacing() {
        assertTrue(WinchRule.inZone(Direction.EAST, 4, WinchRule.RADIUS, -WinchRule.RADIUS));
        assertFalse(WinchRule.inZone(Direction.EAST, 4, WinchRule.RADIUS + 0.1, 0));
        assertFalse(WinchRule.inZone(Direction.EAST, 4, 0, -WinchRule.RADIUS - 0.1));
        assertTrue(WinchRule.inZone(Direction.DOWN, WinchRule.RADIUS, -4, WinchRule.RADIUS));
        assertFalse(WinchRule.inZone(Direction.DOWN, WinchRule.RADIUS + 0.1, -4, 0));
    }

    @Test
    void thePulseIsOnceEveryPulseTicksAndWinchesAreSpreadOverIt() {
        int pulses = 0;
        for (long tick = 0; tick < 200; tick++) {
            pulses += WinchRule.due(tick, 3) ? 1 : 0;
        }
        assertEquals(200 / WinchRule.PULSE_TICKS, pulses);
        assertTrue(WinchRule.due(7, 3) != WinchRule.due(7, 4) || WinchRule.PULSE_TICKS == 1);
    }

    @Test
    void theSpeedIsTheStacksPerPulseOverThePulseLength() {
        assertEquals(8.0, WinchRule.stacksPerSecond(), 1e-9);
    }
}
