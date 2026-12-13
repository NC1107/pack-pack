package dev.nc1107.packpack;

import java.util.List;
import java.util.Map;

/**
 * What the captain's keys mean at the ship's wheel. Each key is one of the helm's movement orders, held as a bit of a
 * mask that the client sends whenever it changes, and the wheel turns to the side the helm is being told to steer.
 */
final class WheelKeys {
    /** The orders in bit order, with the GLFW key that gives each: W, S, A, D, space, left shift and X (a toggle for the dock). */
    static final List<String> ORDERS = List.of("AHEAD", "ASTERN", "PORT", "STBD", "RISE", "DIVE", "DOCK");
    static final Map<String, Integer> GLFW = Map.of("AHEAD", 87, "ASTERN", 83, "PORT", 65, "STBD", 68, "RISE", 32, "DIVE", 340, "DOCK", 88);
    /** The mask that tells the wheel its captain has let go. */
    static final int RELEASE = -1;
    /** How far the wheel turns at full rudder, and how fast it gets there, in degrees and degrees a second. */
    static final double FULL_LOCK = 150.0;
    static final double TURN_RATE = 240.0;

    private WheelKeys() {
    }

    static int bit(String order) {
        return 1 << ORDERS.indexOf(order);
    }

    static boolean held(int mask, String order) {
        return mask != RELEASE && (mask & bit(order)) != 0;
    }

    /** The order a GLFW key gives, or null for a key the wheel does not read. */
    static String orderOf(int glfwKey) {
        return GLFW.entrySet().stream().filter(entry -> entry.getValue() == glfwKey).map(Map.Entry::getKey).findFirst().orElse(null);
    }

    /** -1 for port, 1 for starboard, 0 for neither or both. */
    static int steer(int mask) {
        return (held(mask, "STBD") ? 1 : 0) - (held(mask, "PORT") ? 1 : 0);
    }

    /** The wheel's angle in degrees for a rudder: starboard turns it clockwise as the captain sees it, so the angle is negative. */
    static double targetAngle(int steer) {
        return -steer * FULL_LOCK;
    }

    /** One frame of the wheel's turn towards where it is told to be. */
    static double approach(double angle, double target, double seconds) {
        double step = TURN_RATE * seconds;
        if (Math.abs(target - angle) <= step) {
            return target;
        }
        return angle + Math.copySign(step, target - angle);
    }
}
