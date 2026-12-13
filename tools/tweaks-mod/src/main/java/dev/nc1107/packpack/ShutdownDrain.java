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
 *
 * <p>A chunk whose generation task is never released (client-boot caught one 120 s after the world was saved,
 * the server thread bounded but still looping) keeps the stop loop alive for good, so {@link #giveUp} ends the
 * wait once a stopping server has been draining for {@link #GRACE_NANOS}. The final save that follows the loop
 * still writes every loaded chunk; only the generation work of the stuck chunk is dropped.
 */
public final class ShutdownDrain {

    /** Far longer than a healthy stop needs (well under a second), shorter than any caller's patience. */
    public static final long GRACE_NANOS = 30_000_000_000L;

    private long stopBeganNanos;
    private boolean stopBegan;

    /** About what a tick is allowed; the stop loop calls again straight away, so nothing is lost by returning. */
    public static final long BUDGET_NANOS = 25_000_000L;

    /** True once the server has been stopping for {@link #GRACE_NANOS}; false while it runs. */
    public boolean giveUp(boolean serverRunning, long nowNanos) {
        if (serverRunning) {
            return false;
        }
        if (!stopBegan) {
            stopBegan = true;
            stopBeganNanos = nowNanos;
        }
        return nowNanos - stopBeganNanos >= GRACE_NANOS;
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
