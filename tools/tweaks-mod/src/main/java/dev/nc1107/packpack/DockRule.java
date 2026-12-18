package dev.nc1107.packpack;

import java.util.HashSet;
import java.util.Set;

/**
 * Where the sub lies to dock at a dome airlock and when she counts as docked, apart from the world so it can be tested
 * without a game. The side door's cell is the anchor: docked, it sits out from the airlock door at the end of the dome's
 * pier, level with it, with the starboard side toward the dome, as near as her hull clears the pier, the dome's glass and
 * the floor (see {@link #plan}).
 */
final class DockRule {
    /** Door to door, from the dome's airlock out to the sub's side door, at the nearest and at the furthest the plan tries. */
    static final double GAP = 2.0;
    static final double GAP_MAX = 12.0;
    /** The most the berth is raised over the airlock's own height to keep her keel off the floor. */
    static final double LIFT_MAX = 8.0;
    static final double PLAN_STEP = 1.0;
    /** The final approach first comes to a point this far out from the berth at its height, then goes straight in. */
    static final double STANDOFF = 10.0;
    /** The way in is tried in steps of this many seconds of the ease, for at most this many of them. */
    static final double SWEEP_SECONDS = 0.3;
    static final int SWEEP_STEPS = 1500;
    /** She is in the corridor to the berth when she is this close to its line and height. */
    static final double CORRIDOR = 1.5;
    /** The helm only takes hold of a sub that points this close to beam-on, since it turns her about her door as it eases. */
    static final double TAKE_YAW_DEG = 45.0;
    /** Past this far (on the flat plan) the helm does not take hold of her. */
    static final double CAPTURE = 35.0;
    /** The side door is this close to where it belongs when she counts as aligned. */
    static final double ALIGNED = 4.0;
    static final double ALIGNED_HEIGHT = 4.0;
    static final double ALIGNED_YAW_DEG = 30.0;
    /** The final approach: how fast the helm draws her in and turns her. */
    static final double EASE_SPEED = 1.5;
    static final double EASE_TURN_DEG = 10.0;
    /** She arrived when the commanded pose is this close to the dock pose. */
    static final double ARRIVED = 0.05;
    /** She counts as locked when the real door is this close to the berth: the hold draws her in a little behind the commanded pose, once the trim has taken up the sag. */
    static final double SETTLED = 0.15;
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
        LOCKED("locked"),
        /** In range, but no berth at this door leaves her hull clear of the world, so the helm will not take hold. */
        NO_BERTH("no_berth");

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
     * (local +x) points counter-clockwise of that, and the door lies {@code gap} out and {@code lift} above the airlock's.
     */
    static Pose berth(double doorX, double doorY, double doorZ, int outX, int outZ, double gap, double lift) {
        double bowX = -outZ;
        double bowZ = outX;
        return new Pose(doorX + 0.5 + outX * gap, doorY + 0.5 + lift, doorZ + 0.5 + outZ * gap, Math.atan2(-bowZ, bowX));
    }

    /** Whether the world has something solid in a block cell, or near enough to it that a hull block there is too close. */
    interface Blocked {
        boolean at(int x, int y, int z);
    }

    /** Where she lies: the gap and lift of the berth, and how many hull blocks still lie in blocked cells there. */
    record Plan(double gap, double lift, int contacts, Approach approach, String hit) {
        Plan(double gap, double lift, int contacts) {
            this(gap, lift, contacts, Approach.STANDOFF, "");
        }

        boolean clear() {
            return contacts == 0;
        }
    }

    /** How she comes to the berth from where she is. */
    enum Approach {
        /** To a point STANDOFF out from the berth at its height, then straight in. */
        STANDOFF,
        /** Level over the berth at the height she has, then straight down onto it, for a berth whose standoff is in the way. */
        FROM_ABOVE
    }

    /** The berths alone: the nearest one her hull clears, without asking how she gets there. */
    static Plan plan(double doorX, double doorY, double doorZ, int outX, int outZ, double[][] hull, Blocked blocked) {
        return plan(doorX, doorY, doorZ, outX, outZ, hull, blocked, null, null);
    }

    /**
     * The nearest berth that her hull clears: the first gap and lift at which no hull block lies in a blocked cell, and she
     * can be eased there from {@code from} without a hull block in a solid cell on the way. Her side door level with the
     * airlock's comes first, at the nearest gap that clears (the airlock's pier stands its door at a docked sub's door height),
     * and only when no gap at that height clears is she lifted, a block at a time. {@code hull} is each hull block's offset
     * from the side door's anchor once she lies at the berth's heading and trim. When none clears, the one with the fewest
     * hull blocks in the way.
     */
    static Plan plan(double doorX, double doorY, double doorZ, int outX, int outZ, double[][] hull, Blocked blocked, Pose from,
                     Blocked solid) {
        int gapSteps = (int) Math.round((GAP_MAX - GAP) / PLAN_STEP);
        int liftSteps = (int) Math.round(LIFT_MAX / PLAN_STEP);
        Plan best = null;
        for (int l = 0; l <= liftSteps; l++) {
            for (int g = 0; g <= gapSteps; g++) {
                double gap = GAP + g * PLAN_STEP;
                double lift = l * PLAN_STEP;
                Pose anchor = berth(doorX, doorY, doorZ, outX, outZ, gap, lift);
                int contacts = contacts(anchor, hull, blocked, best == null ? Integer.MAX_VALUE : best.contacts());
                Plan candidate = new Plan(gap, lift, contacts);
                if (contacts == 0 && from != null) {
                    candidate = withWay(candidate, anchor, from, outX, outZ, hull, solid);
                }
                if (best == null || candidate.contacts() < best.contacts()) {
                    best = candidate;
                }
                if (best.clear()) {
                    return best;
                }
            }
        }
        return best;
    }

    /** The plan with the way in that no hull block is in a solid cell on, or the one that hits fewest when there is none. */
    private static Plan withWay(Plan plan, Pose berth, Pose from, int outX, int outZ, double[][] hull, Blocked solid) {
        Plan fewest = null;
        for (Approach approach : Approach.values()) {
            Way way = pathHits(from, berth, outX, outZ, approach, hull, solid);
            int hits = way.hits();
            if (fewest == null || hits < fewest.contacts()) {
                fewest = new Plan(plan.gap(), plan.lift(), hits, approach, way.where());
            }
            if (hits == 0) {
                break;
            }
        }
        return fewest;
    }

    /**
     * How many hull blocks lie in solid cells at the first step of the way in where any do, counting only cells she was not
     * already in when she started: 0 when the whole way is clear.
     */
    private static Way pathHits(Pose from, Pose berth, int outX, int outZ, Approach approach, double[][] hull, Blocked solid) {
        Set<Long> already = new HashSet<>();
        hullCells(from, berth.yaw(), hull, solid, null, already);
        Pose pose = from;
        for (int step = 0; step < SWEEP_STEPS; step++) {
            if (arrived(pose, berth)) {
                return new Way(0, "");
            }
            pose = ease(pose, berth, outX, outZ, SWEEP_SECONDS, approach);
            int hits = hullCells(pose, berth.yaw(), hull, solid, already, null);
            if (hits > 0) {
                return new Way(hits, approach + " " + hits + " blocks at pose " + Math.round(pose.x()) + " " + Math.round(pose.y()) + " "
                        + Math.round(pose.z()));
            }
        }
        return new Way(1, approach + " never arrives");
    }

    private record Way(int hits, String where) {
    }

    /** The hull blocks of a ship lying at a pose (her offsets were made at {@code berthYaw}) that are in solid cells, not counting {@code ignore}; they are added to {@code into}. */
    private static int hullCells(Pose pose, double berthYaw, double[][] hull, Blocked solid, Set<Long> ignore, Set<Long> into) {
        double turn = wrap(pose.yaw() - berthYaw);
        double cos = Math.cos(turn);
        double sin = Math.sin(turn);
        int hits = 0;
        for (double[] offset : hull) {
            int x = (int) Math.floor(pose.x() + offset[0] * cos + offset[2] * sin);
            int y = (int) Math.floor(pose.y() + offset[1]);
            int z = (int) Math.floor(pose.z() - offset[0] * sin + offset[2] * cos);
            if (!solid.at(x, y, z)) {
                continue;
            }
            long cell = ((long) x & 0x3FFFFFF) << 38 | ((long) z & 0x3FFFFFF) << 12 | ((long) y & 0xFFF);
            if (into != null) {
                into.add(cell);
            }
            if (ignore == null || !ignore.contains(cell)) {
                hits++;
            }
        }
        return hits;
    }

    private static int contacts(Pose anchor, double[][] hull, Blocked blocked, int stopAt) {
        int count = 0;
        for (double[] offset : hull) {
            if (blocked.at((int) Math.floor(anchor.x() + offset[0]), (int) Math.floor(anchor.y() + offset[1]),
                    (int) Math.floor(anchor.z() + offset[2]))) {
                if (++count >= stopAt) {
                    return count;
                }
            }
        }
        return count;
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

    static boolean pointsBeamOn(Pose door, Pose berth) {
        return Math.toDegrees(yawError(door.yaw(), berth.yaw())) <= TAKE_YAW_DEG;
    }

    static boolean aligned(Pose door, Pose berth, double speed) {
        return flat(door, berth) <= ALIGNED && Math.abs(door.y() - berth.y()) <= ALIGNED_HEIGHT
                && Math.toDegrees(yawError(door.yaw(), berth.yaw())) <= ALIGNED_YAW_DEG && speed <= SLOW;
    }

    /**
     * What the dock is doing. A held sub stays held until she is told to let go: once DOCK is on and she was in range
     * the helm eases her in, and arrived, she is locked.
     */
    static Phase phase(Pose door, Pose berth, double speed, boolean dockOn, boolean held, boolean arrived, boolean berthClear) {
        if (held && dockOn) {
            return arrived ? Phase.LOCKED : Phase.EASING;
        }
        double distance = flat(door, berth);
        if (distance > CAPTURE) {
            return Phase.FAR;
        }
        if (!berthClear) {
            return Phase.NO_BERTH;
        }
        if (dockOn && speed <= SLOW && pointsBeamOn(door, berth)) {
            return Phase.EASING;
        }
        return aligned(door, berth, speed) ? Phase.ALIGNED : Phase.CLOSING;
    }

    /**
     * Where the commanded pose heads next on the way to the berth. Out in open water she goes to a point STANDOFF out from the
     * berth at the berth's height, so she never changes height beside the glass, and from there, or from anywhere already in
     * line with the berth and at its height, straight in. Closer in than the standoff and off the line she first backs out.
     */
    static Pose waypoint(Pose from, Pose berth, int outX, int outZ) {
        return waypoint(from, berth, outX, outZ, Approach.STANDOFF);
    }

    static Pose waypoint(Pose from, Pose berth, int outX, int outZ, Approach approach) {
        if (approach == Approach.FROM_ABOVE) {
            return fromAbove(from, berth);
        }
        double dx = from.x() - berth.x();
        double dz = from.z() - berth.z();
        double along = dx * outX + dz * outZ;
        double side = -dx * outZ + dz * outX;
        double high = from.y() - berth.y();
        if (Math.abs(side) <= CORRIDOR && Math.abs(high) <= CORRIDOR && along >= -CORRIDOR) {
            return berth;
        }
        if (along < STANDOFF - CORRIDOR) {
            double back = STANDOFF - along;
            return new Pose(from.x() + outX * back, from.y(), from.z() + outZ * back, berth.yaw());
        }
        return new Pose(berth.x() + outX * STANDOFF, berth.y(), berth.z() + outZ * STANDOFF, berth.yaw());
    }

    /** Level to the point over the berth at her own height (or the berth's, if she is lower), then down onto it. */
    private static Pose fromAbove(Pose from, Pose berth) {
        if (flat(from, berth) <= CORRIDOR) {
            return berth;
        }
        return new Pose(berth.x(), Math.max(from.y(), berth.y()), berth.z(), berth.yaw());
    }

    /** One step of the final approach: the commanded pose moves toward the next waypoint by at most the ease speed and turn. */
    static Pose ease(Pose from, Pose berth, int outX, int outZ, double seconds) {
        return ease(from, berth, outX, outZ, seconds, Approach.STANDOFF);
    }

    static Pose ease(Pose from, Pose berth, int outX, int outZ, double seconds, Approach approach) {
        Pose to = waypoint(from, berth, outX, outZ, approach);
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
