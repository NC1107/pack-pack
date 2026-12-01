package dev.nc1107.packpack;

/** The small arithmetic behind the helm's readout: compass bearings and the words for the governor's reasons. */
public final class HelmReadout {
    private HelmReadout() {
    }

    /** The compass bearing (0 north, 90 east) from one point to another, in whole degrees 0..359. */
    public static int bearing(double fromX, double fromZ, double toX, double toZ) {
        double degrees = Math.toDegrees(Math.atan2(toX - fromX, -(toZ - fromZ)));
        return (int) Math.floorMod(Math.round(degrees), 360L);
    }

    /** The heading of the ship from its forward axis's counter-clockwise angle psi, in degrees 0..360. */
    public static double headingOfPsi(double psi) {
        double degrees = -Math.toDegrees(psi) % 360.0;
        return degrees < 0 ? degrees + 360.0 : degrees;
    }

    /** The lang key suffix for what the governor is doing, under hud.packpack_tweaks. */
    public static String governorKey(boolean on, double limit, String reason) {
        if (!on) {
            return "governor_off";
        }
        if (limit >= 1.0) {
            return "governor_clear";
        }
        if (limit > 0.0) {
            return "limited." + reason;
        }
        return "ballast_blow".equals(reason) ? "ballast_blow" : "governed." + reason;
    }

    /** What the telegraph orders amount to: the gearshift is neutral with both or neither. */
    public static String order(boolean ahead, boolean astern) {
        return ahead == astern ? "stop" : ahead ? "ahead" : "astern";
    }
}
