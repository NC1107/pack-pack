package dev.nc1107.packpack;

/**
 * Where a player who respawns under the sea is put, decided from facts alone so that the decision can be tested
 * without a world. {@link LostSub} gathers the facts when the respawn position is chosen and carries out the answer.
 */
final class RespawnPlan {
    /** How far from the decided spot the new player may be and still count as put there. */
    static final double LANDING_TOLERANCE = 1.0;

    enum Choice {
        /** The respawn is fine as the game chose it. */
        STAY,
        /** The escape pod beside the start sub. */
        POD,
        /** A random place in one of the nearest domes, which becomes the player's respawn position. */
        DOME
    }

    private RespawnPlan() {
    }

    /**
     * A bed or anchor the player set themselves and that still stands. A forced respawn position is the dome spot the
     * pack set, and a missing block means the game fell back to the world spawn.
     */
    static boolean ownSpawn(boolean hasRespawnPosition, boolean respawnForced, boolean missingRespawnBlock) {
        return hasRespawnPosition && !respawnForced && !missingRespawnBlock;
    }

    /** The end fight's return portal is the one respawn that is never moved. */
    static Choice choose(boolean fromEndFight, boolean waterAtEye, boolean reachedDome, boolean podDry) {
        if (fromEndFight || !waterAtEye) {
            return Choice.STAY;
        }
        return !reachedDome && podDry ? Choice.POD : Choice.DOME;
    }

    /** Whether the player is where the plan put them, in the level it chose. */
    static boolean landedAt(boolean sameLevel, double[] decided, double[] actual) {
        if (!sameLevel) {
            return false;
        }
        double dx = decided[0] - actual[0];
        double dy = decided[1] - actual[1];
        double dz = decided[2] - actual[2];
        return dx * dx + dy * dy + dz * dz <= LANDING_TOLERANCE * LANDING_TOLERANCE;
    }
}
