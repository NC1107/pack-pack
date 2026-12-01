package dev.nc1107.packpack;

/** The relic computer's reprint rule for a lost keycard, apart from the block so it can be tested without a game. */
final class KeycardPrinter {
    /** The quest text quotes this number, so it comes from the constants file both read. */
    static final long COOLDOWN_TICKS = HelmConstants.integer("chapter1", "keycard_cooldown_ticks");

    private KeycardPrinter() {
    }

    /** Whole seconds, rounded up, until the printer may print again; 0 once it may. */
    static long secondsUntilReady(long now, long readyAt) {
        return now >= readyAt ? 0 : (readyAt - now + 19) / 20;
    }
}
