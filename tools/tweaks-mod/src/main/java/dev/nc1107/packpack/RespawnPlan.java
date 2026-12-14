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
        /** Inside the launched sub's cabin, which holds the sea back at any depth she is rated for. */
        SUB,
        /** The sea floor at the crash scar behind the start sub, in a fresh suit: a sub that cannot take the player in, before a dome. */
        WAKE,
        /** A random place in the dome nearest the sub, for this death only: the next death is decided afresh. */
        DOME
    }

    private RespawnPlan() {
    }

    /**
     * A bed or anchor the player set themselves and that still stands. A forced respawn position is a dome spot an
     * older version of the pack set, and a missing block means the game fell back to the world spawn.
     */
    static boolean ownSpawn(boolean hasRespawnPosition, boolean respawnForced, boolean missingRespawnBlock) {
        return hasRespawnPosition && !respawnForced && !missingRespawnBlock;
    }

    /**
     * The end fight's return portal is the one respawn that is never moved. A sub that can be boarded comes first,
     * wherever she is: it is the only place the player's gear is not the limit. A dome is the last resort, since
     * the domes lie past the suit's rating and the way out of one is only as good as the sub waiting outside it.
     * A respawn at a dome spot an older version forced is dry, but a boardable sub still wins over it: death always
     * puts the player in the cabin, and the dome is only where a lost or flooded sub leaves them.
     */
    static Choice choose(boolean fromEndFight, boolean waterAtEye, boolean forcedDomeSpot, boolean subBoardable, boolean reachedDome,
                         boolean wakeStands) {
        if (fromEndFight || !waterAtEye && !forcedDomeSpot) {
            return Choice.STAY;
        }
        if (subBoardable) {
            return Choice.SUB;
        }
        if (!waterAtEye) {
            return Choice.STAY;
        }
        return !reachedDome && wakeStands ? Choice.WAKE : Choice.DOME;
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
