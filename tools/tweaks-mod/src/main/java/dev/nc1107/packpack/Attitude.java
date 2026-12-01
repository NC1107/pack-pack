package dev.nc1107.packpack;

/**
 * A ship's heading, pitch and roll from where its forward and up axes point in the world.
 * Heading is a compass bearing (north is -z, east is +x, so 0 to 360 clockwise from above), which
 * is what the dome bearing uses; yaw is the same direction in Minecraft's convention (0 south,
 * -90 east). Pitch is positive nose up and roll positive starboard side down.
 */
public record Attitude(double heading, double yaw, double pitch, double roll) {

    public static Attitude of(double[] forward, double[] up) {
        double heading = Math.toDegrees(Math.atan2(forward[0], -forward[2]));
        double yaw = Math.toDegrees(Math.atan2(-forward[0], forward[2]));
        double pitch = Math.toDegrees(Math.asin(clamp(forward[1])));
        double roll = 0;
        double horizontal = Math.hypot(forward[0], forward[2]);
        if (horizontal > 1e-6) {
            double sx = -forward[2] / horizontal;
            double sz = forward[0] / horizontal;
            roll = -Math.toDegrees(Math.asin(clamp(up[0] * sx + up[2] * sz)));
        }
        return new Attitude(wrap(heading, 360), wrap(yaw + 180, 360) - 180, pitch, roll);
    }

    private static double clamp(double v) {
        return Math.max(-1, Math.min(1, v));
    }

    private static double wrap(double degrees, double period) {
        double r = degrees % period;
        return r < 0 ? r + period : r;
    }
}
