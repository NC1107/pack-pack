package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertEquals;

import net.minecraft.world.phys.Vec3;
import org.junit.jupiter.api.Test;

class StuckSwimmerTest {
    @Test
    void aSwimmerThatKeepsTryingWithoutHeadwayIsNudgedOnlyAfterTheWait() {
        assertEquals(StuckSwimmer.Verdict.KEEP, StuckSwimmer.judge(0.2, StuckSwimmer.STUCK_TICKS - 1, true));
        assertEquals(StuckSwimmer.Verdict.NUDGE, StuckSwimmer.judge(0.2, StuckSwimmer.STUCK_TICKS, true));
    }

    @Test
    void headwayOrRestingStartsTheWaitAgain() {
        assertEquals(StuckSwimmer.Verdict.MOVED_ON, StuckSwimmer.judge(StuckSwimmer.MIN_PROGRESS, 400, true));
        assertEquals(StuckSwimmer.Verdict.MOVED_ON, StuckSwimmer.judge(0.0, 400, false));
    }

    @Test
    void thePushGoesSidewaysAndUpOnlyWithWaterAbove() {
        Vec3 up = StuckSwimmer.push(0.0, true);
        assertEquals(StuckSwimmer.PUSH_SIDEWAYS, up.x, 1e-9);
        assertEquals(StuckSwimmer.PUSH_UP, up.y, 1e-9);
        assertEquals(0.0, StuckSwimmer.push(Math.PI / 2, false).y, 1e-9);
        assertEquals(StuckSwimmer.PUSH_SIDEWAYS, StuckSwimmer.push(Math.PI / 2, false).z, 1e-9);
    }
}
