package dev.nc1107.packpack;

import java.util.function.BooleanSupplier;
import java.util.function.LongSupplier;

/**
 * The time budget for a chunk map's unload loop once the server is stopping.
 *
 * <p>Vanilla stops by ticking the chunk sources with "there is always time left" until nothing is left to do.
 * The unload loop reads that as no limit, and an unload whose chunk is still held by a generation task puts
 * itself back on the queue it is draining, so one call never returns. Generation steps that finish on the server
 * thread (and the ones not yet started, which only start from the next tick) then never run, the chunk is never
 * released, and the server thread spins at full speed for as long as the process lives.
 * Bounding each call hands the thread back to the stop loop, which runs those tasks between calls.
 */
public final class ShutdownDrain {

    /** About what a tick is allowed; the stop loop calls again straight away, so nothing is lost by returning. */
    public static final long BUDGET_NANOS = 25_000_000L;

    private ShutdownDrain() {
    }

    /** The supplier the unload loop should ask: the original while the server runs, a bounded one once it stops. */
    public static BooleanSupplier bound(BooleanSupplier hasMoreTime, boolean serverRunning, LongSupplier nanos) {
        if (serverRunning) {
            return hasMoreTime;
        }
        long deadline = nanos.getAsLong() + BUDGET_NANOS;
        return () -> hasMoreTime.getAsBoolean() && nanos.getAsLong() < deadline;
    }
}
