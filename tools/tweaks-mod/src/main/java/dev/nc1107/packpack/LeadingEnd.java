package dev.nc1107.packpack;

/**
 * Which end of the hull leads along the ship's velocity. The governor's look-ahead and bumper rays start
 * at that end, so a ridge or wall behind the stern is seen while the ship backs towards it, and the
 * distances count from the face that would touch it first.
 */
record LeadingEnd(boolean bow, double plotX) {
    /**
     * dir is the horizontal direction of travel and forward the bow's horizontal direction in the world
     * (neither needs to be normalised). A ship at rest or moving sideways is read by its bow.
     */
    static LeadingEnd of(double[] dir, double forwardX, double forwardZ, int plotMinX, int plotMaxX) {
        boolean bow = dir[0] * forwardX + dir[1] * forwardZ >= 0;
        return new LeadingEnd(bow, bow ? plotMaxX + 1 : plotMinX);
    }
}
