package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertEquals;

import org.junit.jupiter.api.Test;

class DeepHookTest {
    @Test
    void aDeepHookNeverRisesAndAlwaysSinks() {
        assertEquals(-DeepHook.SINK_SPEED, DeepHook.sink(0.15), "the bobbing lift is cancelled");
        assertEquals(-DeepHook.SINK_SPEED, DeepHook.sink(0.0));
        assertEquals(-0.3, DeepHook.sink(-0.3), "a bite's tug down is kept");
    }
}
