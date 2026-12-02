package dev.nc1107.packpack;

import java.util.Optional;

/** A bearing and a distance on the sea's flat plan, the way a person reads them off a compass. */
public final class Compass {
    private static final String[] POINTS = {"north", "north-east", "east", "south-east", "south", "south-west", "west", "north-west"};

    private Compass() {
    }

    /** Degrees clockwise from north, 0 to 359, for a step of dx east and dz south (z grows southwards in the world). */
    public static int bearing(double dx, double dz) {
        int degrees = (int) Math.round(Math.toDegrees(Math.atan2(dx, -dz)));
        return Math.floorMod(degrees, 360);
    }

    /** The eight point name that a bearing falls under. */
    public static String point(int bearing) {
        return POINTS[Math.floorMod((int) Math.round(bearing / 45.0), 8)];
    }

    /** The eight point name of the way from one place to another; empty when they are the same block. */
    public static Optional<String> direction(double fromX, double fromZ, double toX, double toZ) {
        double dx = toX - fromX;
        double dz = toZ - fromZ;
        return Math.round(Math.hypot(dx, dz)) == 0 ? Optional.empty() : Optional.of(point(bearing(dx, dz)));
    }

    /** "342 blocks to the north-east, bearing 045", from one place to another; the heights do not count. */
    public static String describe(double fromX, double fromZ, double toX, double toZ) {
        double dx = toX - fromX;
        double dz = toZ - fromZ;
        long distance = Math.round(Math.hypot(dx, dz));
        if (distance == 0) {
            return "right here";
        }
        int bearing = bearing(dx, dz);
        return String.format("%d %s to the %s, bearing %03d", distance, distance == 1 ? "block" : "blocks", point(bearing), bearing);
    }
}
