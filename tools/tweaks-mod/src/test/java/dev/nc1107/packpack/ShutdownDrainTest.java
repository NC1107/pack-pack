package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertSame;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.util.concurrent.atomic.AtomicLong;
import java.util.function.BooleanSupplier;
import org.junit.jupiter.api.Test;

class ShutdownDrainTest {

    private static final BooleanSupplier ALWAYS = () -> true;

    @Test
    void aRunningServerKeepsVanillasOwnBudget() {
        assertSame(ALWAYS, ShutdownDrain.bound(ALWAYS, true, () -> 0L));
    }

    @Test
    void aStoppingServerGetsOneBoundedCallAtATime() {
        AtomicLong now = new AtomicLong(1_000);
        BooleanSupplier bounded = ShutdownDrain.bound(ALWAYS, false, now::get);

        assertTrue(bounded.getAsBoolean());
        now.addAndGet(ShutdownDrain.BUDGET_NANOS - 1);
        assertTrue(bounded.getAsBoolean());
        now.addAndGet(1);
        assertFalse(bounded.getAsBoolean(), "an unload loop that never runs dry must still hand the thread back");
    }

    @Test
    void eachCallStartsItsOwnBudget() {
        AtomicLong now = new AtomicLong(0);
        BooleanSupplier first = ShutdownDrain.bound(ALWAYS, false, now::get);
        now.addAndGet(10 * ShutdownDrain.BUDGET_NANOS);
        BooleanSupplier second = ShutdownDrain.bound(ALWAYS, false, now::get);

        assertFalse(first.getAsBoolean());
        assertTrue(second.getAsBoolean());
    }

    @Test
    void theBoundNeverGrantsTimeVanillaRefused() {
        BooleanSupplier bounded = ShutdownDrain.bound(() -> false, false, () -> 0L);

        assertFalse(bounded.getAsBoolean());
    }

    @Test
    void aRunningServerNeverGivesUp() {
        ShutdownDrain drain = new ShutdownDrain();

        assertFalse(drain.giveUp(true, 0L));
        assertFalse(drain.giveUp(true, 10 * ShutdownDrain.GRACE_NANOS));
    }

    @Test
    void aStoppingServerGivesUpOnceTheGraceHasPassed() {
        ShutdownDrain drain = new ShutdownDrain();

        assertFalse(drain.giveUp(false, 5_000L));
        assertFalse(drain.giveUp(false, 5_000L + ShutdownDrain.GRACE_NANOS - 1));
        assertTrue(drain.giveUp(false, 5_000L + ShutdownDrain.GRACE_NANOS));
    }
}
