package dev.nc1107.packpack;

/**
 * Where the sub lies to dock at a dome airlock and when she counts as docked, apart from the world so it can be tested
 * without a game. The side door's cell is the anchor: docked, it sits {@link #GAP} blocks out from the airlock door
 * with the starboard side toward the dome.
 */
final class DockRule {
    /** Door to door, from the dome's airlock out to the sub's side door. */
    static final double GAP = 2.0;
    /** Past this far (on the flat plan) the helm does not take hold of her. */
    static final double CAPTURE = 25.0;
    /** The side door is this close to where it belongs when she counts as aligned. */
    static final double ALIGNED = 4.0;
    static final double ALIGNED_HEIGHT = 4.0;
    static final double ALIGNED_YAW_DEG = 30.0;
    /** The final approach: how fast the helm draws her in and turns her. */
    static final double EASE_SPEED = 1.5;
    static final double EASE_TURN_DEG = 10.0;
    /** She arrived when the commanded pose is this close to the dock pose. */
    static final double ARRIVED = 0.05;
    /** A docked sub pushed this far from her berth has broken free. */
    static final double DRIFT_LIMIT = 8.0;
    /** A sub that is going faster than this over the ground is not lining up; the helm only takes hold of a slow one. */
    static final double SLOW = 3.0;

    enum Phase {
        /** Out of the capture range, or no airlock to dock at. */
        FAR("far"),
        /** In range but not in line, or too fast for the helm to take hold. */
        CLOSING("closing"),
        /** In line and slow enough, and DOCK is not on. */
        ALIGNED("aligned"),
        /** DOCK is on and the helm is easing her into the berth. */
        EASING("easing"),
        LOCKED("locked");

        private final String key;

        Phase(String key) {
            this.key = key;
        }

        String key() {
            return key;
        }

        boolean holding() {
            return this == EASING || this == LOCKED;
        }
    }

    /** A point in the world and the heading of a ship there, as the direction of her bow's x and z and the yaw they give. */
    record Pose(double x, double y, double z, double yaw) {
    }

    private DockRule() {
    }

    /**
     * The pose of the side door's anchor when docked, and the yaw of the ship there, for an airlock door cell (its lower
     * block) that faces out toward the sea along (outX, outZ). Her starboard side (local +z) looks at the dome, so her bow
     * (local +x) points counter-clockwise of that, and the door lies {@link #GAP} out and {@code lift} above the airlock's.
     */
    static Pose berth(double doorX, double doorY, double doorZ, int outX, int outZ, double lift) {
        double bowX = -outZ;
        double bowZ = outX;
        return new Pose(doorX + 0.5 + outX * GAP, doorY + 0.5 + lift, doorZ + 0.5 + outZ * GAP, Math.atan2(-bowZ, bowX));
    }

    /** The most the berth is raised over the airlock's own height to keep her keel off the floor. */
    static final double LIFT_MAX = 4.0;
    static final double KEEL_CLEARANCE = 1.0;

    /**
     * How far to hold her over the airlock's height so that her keel clears a floor whose highest top under the berth is
     * floorTop: the berth's door height less the door's height over the keel is where her keel would lie unlifted.
     */
    static double lift(double floorTop, double berthY, double doorOverKeel) {
        double needed = floorTop + KEEL_CLEARANCE - (berthY - doorOverKeel);
        return Math.max(0.0, Math.min(LIFT_MAX, needed));
    }

    /** The bow's direction for a yaw: the world's x and z of her local +x. */
    static double[] bow(double yaw) {
        return new double[] {Math.cos(yaw), -Math.sin(yaw)};
    }

    /** The angle between two yaws, in radians, 0 to pi. */
    static double yawError(double a, double b) {
        return Math.abs(wrap(a - b));
    }

    static double wrap(double angle) {
        double wrapped = (angle + Math.PI) % (2 * Math.PI);
        return (wrapped < 0 ? wrapped + 2 * Math.PI : wrapped) - Math.PI;
    }

    static double flat(Pose a, Pose b) {
        return Math.hypot(a.x() - b.x(), a.z() - b.z());
    }

    static double distance(Pose a, Pose b) {
        return Math.sqrt(Math.pow(flat(a, b), 2) + Math.pow(a.y() - b.y(), 2));
    }

    static boolean aligned(Pose door, Pose berth, double speed) {
        return flat(door, berth) <= ALIGNED && Math.abs(door.y() - berth.y()) <= ALIGNED_HEIGHT
                && Math.toDegrees(yawError(door.yaw(), berth.yaw())) <= ALIGNED_YAW_DEG && speed <= SLOW;
    }

    /**
     * What the dock is doing. A held sub stays held until she is told to let go: once DOCK is on and she was in range
     * the helm eases her in, and arrived, she is locked.
     */
    static Phase phase(Pose door, Pose berth, double speed, boolean dockOn, boolean held, boolean arrived) {
        if (held && dockOn) {
            return arrived ? Phase.LOCKED : Phase.EASING;
        }
        double distance = flat(door, berth);
        if (distance > CAPTURE) {
            return Phase.FAR;
        }
        if (dockOn && speed <= SLOW) {
            return Phase.EASING;
        }
        return aligned(door, berth, speed) ? Phase.ALIGNED : Phase.CLOSING;
    }

    /** One step of the final approach: the commanded pose moves toward the berth by at most the ease speed and turn. */
    static Pose ease(Pose from, Pose to, double seconds) {
        double dx = to.x() - from.x();
        double dy = to.y() - from.y();
        double dz = to.z() - from.z();
        double distance = Math.sqrt(dx * dx + dy * dy + dz * dz);
        double step = EASE_SPEED * seconds;
        double fraction = distance <= step ? 1.0 : step / distance;
        double turn = Math.toRadians(EASE_TURN_DEG) * seconds;
        double yawGap = wrap(to.yaw() - from.yaw());
        double yaw = Math.abs(yawGap) <= turn ? to.yaw() : from.yaw() + Math.copySign(turn, yawGap);
        return new Pose(from.x() + dx * fraction, from.y() + dy * fraction, from.z() + dz * fraction, yaw);
    }

    static boolean arrived(Pose commanded, Pose berth) {
        return distance(commanded, berth) <= ARRIVED
                && yawError(commanded.yaw(), berth.yaw()) <= Math.toRadians(0.5);
    }

    /** She has been knocked loose: the real door is further from where the helm holds it (the commanded pose) than the drift limit. */
    static boolean brokeFree(Pose door, Pose commanded) {
        return distance(door, commanded) > DRIFT_LIMIT;
    }
}
