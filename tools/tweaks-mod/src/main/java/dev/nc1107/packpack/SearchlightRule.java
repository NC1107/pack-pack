package dev.nc1107.packpack;

/**
 * When and where a hull searchlight's glow is held, with no game objects in it so the cadence and the geometry are unit tested.
 * <p>
 * A light block in a ship's plot lights only the plot, never the sea around the ship (measured on the launched sub:
 * block light 15 at the lamp, 0 everywhere in the world). So the lamp holds {@link #BEAM_COUNT} beam entities in the world
 * along the line its lens looks down, which the client's dynamic lights (the same ones that light the diving lamp) read as
 * light sources: a string of them is a searchlight, where one point was only a pool. The line is cast to the first solid
 * surface and the last beam is held just in front of it, so the floor or a wall ahead is lit and nothing is lit behind it.
 * The entities are never saved, and they are owned by the lamp: they follow it every {@link #REFRESH_TICKS} ticks and end
 * themselves when the lamp has not looked after them for {@link #STALE_TICKS}.
 */
final class SearchlightRule {
    /** How many beams a lamp holds, always: fewer lit blocks gather the beams closer, none are made or dropped as the floor comes and goes. */
    static final int BEAM_COUNT = 6;
    /** How far the line is cast, in blocks from where it starts. */
    static final double CAST_LENGTH = 30.0;
    /** The line starts this far ahead of the lens block's centre, clear of the lamp's own housing. */
    static final double LENS_CLEARANCE = 0.9;
    /** The last beam is held this far in front of the surface the line meets, close enough to light it, far enough to be in the water. */
    static final double SURFACE_MARGIN = 1.5;
    /** The beams are never gathered closer to the lens than this, so a lamp pressed against a wall still lights it. */
    static final double MIN_LENGTH = 0.5;
    /** Where the beams sit along the lit length, from the lens to its end; light fades with distance, so they are spread a little more thickly near the lamp. */
    static final double[] FRACTIONS = {1.0 / 6, 2.0 / 6, 3.0 / 6, 4.0 / 6, 5.0 / 6, 1.0};
    /** How steeply a lens that looks level is tipped down, as a drop for every block ahead, so the line reaches a floor a few blocks below the sub (about 10 degrees). */
    static final double TILT_SLOPE = 0.18;
    /** A lens that looks more steeply up or down than this is left as it is. */
    static final double LEVEL_LIMIT = 0.5;
    /** A beam on a level line is held no higher than this above the floor under it, which a light that reaches only a few blocks needs to light the floor at all. */
    static final double FLOOR_CLEARANCE = 1.5;
    /** How far below a beam's place the floor is looked for. */
    static final double FLOOR_PROBE = 14.0;
    /** The lamp moves its beams and casts its line this often; the entity tracker smooths the rest on the client. */
    static final int REFRESH_TICKS = 4;
    /** How often a beam checks that its lamp still wants it. */
    static final int CHECK_TICKS = 20;
    /** A lamp that has not ticked for this long has been unloaded or frozen, and its beams go out. */
    static final int STALE_TICKS = 40;
    private static final double MOVED_SQ = 0.01;

    private SearchlightRule() {
    }

    /** Whether this lamp refreshes on this tick; lamps are spread over the cadence by their position so they never all run together. */
    static boolean due(long gameTime, long salt) {
        return Math.floorMod(gameTime + salt, REFRESH_TICKS) == 0;
    }

    /** Whether a beam has to be moved: a block's hundredth is not worth a packet. */
    static boolean moved(double dx, double dy, double dz) {
        return dx * dx + dy * dy + dz * dz > MOVED_SQ;
    }

    /** Whether a lamp last ticked at {@code lastTicked} still looks after its beams at {@code now}. */
    static boolean looksAfter(long lastTicked, long now) {
        return now - lastTicked <= STALE_TICKS;
    }

    /** Whether a lens looking along (x, y, z) is a level one, whose line is tipped down and whose beams keep to the floor. */
    static boolean level(double x, double y, double z) {
        return Math.abs(y) / Math.sqrt(x * x + y * y + z * z) < LEVEL_LIMIT;
    }

    /** How high a beam on the line at {@code y} is held when the floor under it has its top at {@code floorTop}. */
    static double hover(double y, double floorTop) {
        return Math.min(y, floorTop + FLOOR_CLEARANCE);
    }

    /** The unit direction the line is cast in for a lens looking along (x, y, z): a level lens is tipped down, a steep one is not. */
    static double[] aim(double x, double y, double z) {
        double flat = Math.hypot(x, z);
        double lean = level(x, y, z) ? TILT_SLOPE * flat : 0.0;
        double dy = y - lean;
        double scale = Math.sqrt(x * x + dy * dy + z * z);
        return new double[] {x / scale, dy / scale, z / scale};
    }

    /** The length of the lit line when the cast went {@code cast} blocks before it {@code hit} something or ran out. */
    static double litLength(double cast, boolean hit) {
        return Math.max(MIN_LENGTH, hit ? cast - SURFACE_MARGIN : cast);
    }

    /** How far from where the line starts the beam with that index is held, given the lit length. */
    static double stop(int index, double litLength) {
        return FRACTIONS[index] * litLength;
    }
}
