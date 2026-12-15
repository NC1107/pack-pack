package dev.nc1107.packpack;

/**
 * When and where a hull searchlight's glow is held, with no game objects in it so the cadence is unit tested.
 * <p>
 * A light block in a ship's plot lights only the plot, never the sea around the ship (measured on the launched sub:
 * block light 15 at the lamp, 0 everywhere in the world). So the lamp holds a beam entity in the world {@link #BEAM_DISTANCE}
 * blocks ahead of its lens, which the client's dynamic lights (the same ones that light the diving lamp) read as a
 * light source. The entity is never saved, and it is owned by the lamp: it follows it every {@link #REFRESH_TICKS}
 * ticks and ends itself when the lamp has not looked after it for {@link #STALE_TICKS}.
 */
final class SearchlightRule {
    /** How far ahead of the lens the glow is held, in blocks along the lamp's facing. */
    static final double BEAM_DISTANCE = 7.0;
    /** The lamp moves its beam this often; the entity tracker smooths the rest on the client. */
    static final int REFRESH_TICKS = 2;
    /** How often a beam checks that its lamp still wants it. */
    static final int CHECK_TICKS = 20;
    /** A lamp that has not ticked for this long has been unloaded or frozen, and its beam goes out. */
    static final int STALE_TICKS = 40;
    private static final double MOVED_SQ = 0.01;

    private SearchlightRule() {
    }

    /** Whether this lamp refreshes on this tick; lamps are spread over the cadence by their position so they never all run together. */
    static boolean due(long gameTime, long salt) {
        return Math.floorMod(gameTime + salt, REFRESH_TICKS) == 0;
    }

    /** Whether the beam has to be moved: a block's hundredth is not worth a packet. */
    static boolean moved(double dx, double dy, double dz) {
        return dx * dx + dy * dy + dz * dz > MOVED_SQ;
    }

    /** Whether a lamp last ticked at {@code lastTicked} still looks after its beam at {@code now}. */
    static boolean looksAfter(long lastTicked, long now) {
        return now - lastTicked <= STALE_TICKS;
    }
}
