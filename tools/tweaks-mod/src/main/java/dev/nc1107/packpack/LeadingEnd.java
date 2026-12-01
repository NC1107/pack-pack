package dev.nc1107.packpack;

/**
 * Which end of the hull leads along the ship's velocity. The governor's look-ahead and bumper rays start
 * at that end, so a ridge or wall behind the stern is seen while the ship backs towards it, and the
 * distances count from the face that would touch it first.
 */
record LeadingEnd(boolean bow, double plotX) {
    /**
     * The horizontal way a ship is going as a unit vector (zero for none): along its velocity once it moves faster than
     * minSpeed, and below that the way the drive pushes it, the bow's way ahead or with no order and the stern's way
     * astern. A sub crawling astern at the bottom of a governor step is slower than the speed where its drift is read, and
     * would otherwise look the other way, away from what it backs onto.
     */
    static double[] travel(double velocityX, double velocityZ, double forwardX, double forwardZ, double minSpeed, int order) {
        double side = order < 0 ? -1.0 : 1.0;
        boolean moving = Math.hypot(velocityX, velocityZ) >= minSpeed;
        double dx = moving ? velocityX : side * forwardX;
        double dz = moving ? velocityZ : side * forwardZ;
        double norm = Math.hypot(dx, dz);
        return norm < 1e-9 ? new double[]{0, 0} : new double[]{dx / norm, dz / norm};
    }

    /**
     * dir is the horizontal direction of travel and forward the bow's horizontal direction in the world
     * (neither needs to be normalised). A ship at rest or moving sideways is read by its bow.
     */
    static LeadingEnd of(double[] dir, double forwardX, double forwardZ, int plotMinX, int plotMaxX) {
        boolean bow = dir[0] * forwardX + dir[1] * forwardZ >= 0;
        return new LeadingEnd(bow, bow ? plotMaxX + 1 : plotMinX);
    }
}
