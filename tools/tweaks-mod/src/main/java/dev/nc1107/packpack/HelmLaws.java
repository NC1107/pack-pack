package dev.nc1107.packpack;

import java.util.List;
import java.util.Map;

/**
 * The relic helm's laws as small pure functions of numbers: the council gyro's yaw servo, the depth
 * target, and the terrain governor. They have no Minecraft in them so the same arithmetic runs in
 * JUnit, in the block entity, and in tools/e2e/helmsim.py, which replays them over a heightfield.
 * tests/e2e/fixtures/governor_cases.json holds the two implementations to the same answers.
 *
 * Everything is in the units of helm_constants.json. A floor "surface" is the top face of the floor's
 * highest block, and the keel is the world height of the hull's lowest point.
 */
public final class HelmLaws {
    /** A stopped sub is treated as moving this fast by the climb budget, so it can always start to move. */
    public static final double V_FLOOR = 0.25;
    /** The order the governor's reasons win in. */
    public static final List<String> REASONS = List.of("ballast_blow", "unloaded", "wall", "rising_ground");
    /** The bumper rays, in the order the telemetry lists them. */
    public static final List<String> RAYS = List.of("port", "centre", "starboard", "sail");

    private HelmLaws() {
    }

    public static double clamp(double value, double low, double high) {
        return Math.max(low, Math.min(high, value));
    }

    /** The angle difference folded into -pi..pi. */
    public static double wrap(double angle) {
        double r = (angle + Math.PI) % (2 * Math.PI);
        if (r < 0) {
            r += 2 * Math.PI;
        }
        return r - Math.PI;
    }

    // ---- yaw ----------------------------------------------------------------------------------------------

    public record Yaw(double omegaMax, double kPsi, double kW, double kFf, double tauMax, double inertiaFallback) {
        public static Yaw load() {
            return new Yaw(HelmConstants.number("yaw", "omega_max"), HelmConstants.number("yaw", "k_psi"),
                    HelmConstants.number("yaw", "k_w"), HelmConstants.number("yaw", "k_ff"),
                    HelmConstants.number("yaw", "tau_max"), HelmConstants.number("yaw", "i_yaw_fallback"));
        }
    }

    /**
     * The yaw servo. Angles are counter-clockwise seen from above (the sense local +y turns in, which is to
     * port), so a compass heading h is psi = -h. PORT gives a target rate of +omega_max, STBD -omega_max, and
     * with neither held the servo steers back to the heading it had when the keys were let go.
     * The drag feed-forward k_ff matters: a P-only rate loop would settle at K_W / (K_W + drag) of its target.
     */
    public static final class YawServo {
        private final Yaw yaw;
        private boolean holding;
        private double psiHold;
        private double psi;
        private boolean seen;
        private Double restored;

        public YawServo(Yaw yaw) {
            this.yaw = yaw;
        }

        /** Steers for a heading remembered from before (a saved world): the nearest turn to it from wherever the ship is. */
        public void restoreHold(double psiHold) {
            this.restored = psiHold;
        }

        /** The heading being held, counter-clockwise radians wrapped to the current turn, or null while turning. */
        public Double heldPsi() {
            return holding ? Double.valueOf(psiHold) : null;
        }

        /** The torque about local +y, in N m, for this physics step. */
        public double torque(boolean port, boolean stbd, double rawPsi, double omega, double inertia) {
            psi = seen ? psi + wrap(rawPsi - psi) : rawPsi;
            seen = true;
            double target;
            if (port != stbd) {
                holding = false;
                restored = null;
                target = port ? yaw.omegaMax() : -yaw.omegaMax();
            } else {
                if (!holding) {
                    holding = true;
                    psiHold = restored != null ? psi + wrap(restored - psi) : psi;
                    restored = null;
                }
                target = clamp(yaw.kPsi() * (psiHold - psi), -yaw.omegaMax(), yaw.omegaMax());
            }
            return clamp(inertia * (yaw.kW() * (target - omega) + yaw.kFf() * target), -yaw.tauMax(), yaw.tauMax());
        }
    }

    // ---- depth --------------------------------------------------------------------------------------------

    public record Depth(double clearanceDefault, double clearanceMin, double clearanceMax, double nudgeM, double ceilingY,
                        double surfaceY, double hullMargin, double keelToDepthRef, int writeEveryTicks, int nudgeEveryTicks) {
        public static Depth load() {
            return new Depth(HelmConstants.number("depth", "clearance_default"), HelmConstants.number("depth", "clearance_min"),
                    HelmConstants.number("depth", "clearance_max"), HelmConstants.number("depth", "nudge_m"),
                    HelmConstants.number("depth", "ceiling_y"), HelmConstants.number("depth", "surface_y"),
                    HelmConstants.number("depth", "hull_margin"), HelmConstants.number("depth", "keel_to_depth_ref"),
                    HelmConstants.integer("depth", "write_every_ticks"), HelmConstants.integer("depth", "nudge_every_ticks"));
        }

        /** The depth the onboard computer shows (metres below the surface) for a keel height. */
        public double keelToDepth(double keelY) {
            return surfaceY - keelY - keelToDepthRef;
        }

        public double clampClearance(double clearance) {
            return clamp(clearance, clearanceMin, clearanceMax);
        }

        /** The shallowest depth the sail may be at: its top stays under the ceiling that keeps it out of the toxic air. */
        public double shallowestDepth(double sailTop) {
            return keelToDepth(ceilingY - sailTop);
        }

        /** The deepest depth the hull is rated for, less the margin. */
        public double deepestDepth(double hullLimit) {
            return hullLimit - hullMargin;
        }

        /**
         * The TargetDepth that keeps the keel at or above a keel height: rounded towards the surface, since the
         * computer takes whole metres and the keel sits at (surface - ref - T) at a hover.
         */
        public int depthCommand(double keelY) {
            return (int) Math.floor(keelToDepth(keelY) + 1e-6);
        }

        /** The shallowest TargetDepth that keeps the sail under the ceiling: rounded down into the water, never above it. */
        public int shallowestCommand(double sailTop) {
            return (int) Math.ceil(shallowestDepth(sailTop) - 1e-6);
        }

        public int deepestCommand(double hullLimit) {
            return (int) Math.floor(deepestDepth(hullLimit) + 1e-6);
        }

        /** The two clamps on a TargetDepth: the hull's rated depth, then the sail ceiling, which wins if they ever disagree. */
        private int withinLimits(int command, double sailTop, double hullLimit) {
            return Math.max(Math.min(command, deepestCommand(hullLimit)), shallowestCommand(sailTop));
        }

        /** FOLLOW's TargetDepth: the keel clears floorMax by the clearance (never under 3 blocks), inside the clamps. */
        public int followCommand(double sailTop, double hullLimit, double floorMax, double clearance) {
            double keel = Math.max(floorMax + clampClearance(clearance), floorMax + 3.0);
            return withinLimits(depthCommand(keel), sailTop, hullLimit);
        }

        /** HOLD's TargetDepth: the captured depth inside the same clamps, which are the only ones HOLD has. */
        public int holdCommand(double sailTop, double hullLimit, double depthM) {
            return withinLimits((int) Math.floor(depthM + 1e-6), sailTop, hullLimit);
        }

        /** The launch write: T = floor(surface - ref - (floor top + clearance)), so the lift-off clears the floor by the default. */
        public int launchCommand(double floorSurface) {
            return depthCommand(floorSurface + clearanceDefault);
        }

        /** The helm writes into the computer only when the target moved by the nudge or more. */
        public boolean shouldWrite(Integer written, int target) {
            return written == null || Math.abs(target - written) >= nudgeM;
        }
    }

    // ---- terrain governor ---------------------------------------------------------------------------------

    /** The drive steps, ascending. The drive turns the screw at cruise_mps times a step, and 0 is the BRAKE link. */
    public static final List<Double> STEPS = List.of(0.0, 0.125, 0.25, 0.5, 1.0);

    public record Governor(double lookaheadS, double lookaheadMin, double lookaheadMax, double step, int columns, double cMin,
                           double vyClimb, double lagS, double stopTauS, double bumperMargin, int releaseTicks,
                           double launchClearance, int checkEveryTicks, double cruiseMps) {
        public static Governor load() {
            return new Governor(HelmConstants.number("governor", "lookahead_s"), HelmConstants.number("governor", "lookahead_min"),
                    HelmConstants.number("governor", "lookahead_max"), HelmConstants.number("governor", "step"),
                    HelmConstants.integer("governor", "columns"), HelmConstants.number("governor", "c_min"),
                    HelmConstants.number("governor", "vy_climb"), HelmConstants.number("governor", "lag_s"),
                    HelmConstants.number("governor", "stop_tau_s"), HelmConstants.number("governor", "bumper_margin"),
                    HelmConstants.integer("governor", "release_ticks"), HelmConstants.number("governor", "launch_clearance"),
                    HelmConstants.integer("governor", "check_every_ticks"), HelmConstants.number("plant", "cruise_mps"));
        }

        /** How far ahead the floor is read: what the sub covers in lookahead_s at cruise, whatever speed it holds now. */
        public double lookahead() {
            return clamp(lookaheadS * cruiseMps, lookaheadMin, lookaheadMax);
        }

        /** How far ahead of the bow a bumper ray must reach to see every wall that could limit the cruise speed. */
        public double bumperReach() {
            return cruiseMps * stopTauS + bumperMargin;
        }

        /** The largest drive step whose steady speed is within a speed limit; 0 (the brake) under the smallest step's. */
        public double stepFor(double limit) {
            double allowed = 0.0;
            for (double r : STEPS) {
                if (cruiseMps * r <= limit) {
                    allowed = r;
                }
            }
            return allowed;
        }

        /** The step above a step, or the step itself at the top. */
        public double stepAbove(double r) {
            for (double candidate : STEPS) {
                if (candidate > r) {
                    return candidate;
                }
            }
            return r;
        }
    }

    /**
     * What one governor check sees. samples are (distance from the bow, highest floor surface across the beam)
     * pairs along the velocity, NaN where a chunk is not loaded; walls maps a ray name to the distance of its first
     * hit, absent or null for none. The law is a limit on the speed the sub should hold, so the speed it has now
     * is not an input.
     */
    public record Input(double keel, List<double[]> samples, Map<String, Double> walls, boolean launching, Double clearanceBelow) {
    }

    /** limit is the drive step in force (1 full, 0 the brake); upTicks counts how long a higher step has been allowed. */
    public record State(double limit, String reason, int upTicks) {
        public static final State CLEAR = new State(1.0, null, 0);

        public boolean braking() {
            return limit <= 0.0;
        }

        public boolean limiting() {
            return limit < 1.0;
        }
    }

    /**
     * Whether the governor lever reads on. A helm reloaded under a step is still settling while its links join their
     * networks, and the lever it has not heard from reads off: that must not drop the saved step, so until it settles
     * a limiting governor keeps the last word.
     */
    public static boolean governorSwitch(boolean last, boolean heard, boolean settling, State state) {
        return settling && state.limiting() ? last : heard;
    }

    /** Why the governor limits, what for (the distance of the sample or ray that did it), and the speed it allows. */
    public record Decision(String reason, double obstacleDistance, String obstacleRay, double speedLimit) {
    }

    public record Step(State state, Decision decision) {
    }

    private record Limit(double speed, double distance, String ray) {
    }

    /** G1: the speed at which the sub reaches each rise just as the depth servo has lifted the keel over it. */
    static Limit risingGround(Governor gov, Input input) {
        Limit slowest = new Limit(Double.POSITIVE_INFINITY, Double.NaN, null);
        for (double[] sample : input.samples()) {
            double need = sample[1] + gov.cMin() - input.keel();
            if (need > 0) {
                double speed = sample[0] / (gov.lagS() + need / gov.vyClimb());
                if (speed < slowest.speed()) {
                    slowest = new Limit(speed, sample[0], null);
                }
            }
        }
        return slowest;
    }

    /** G2: the speed from which the sub stops short of each bumper ray's hit, keeping the margin; none inside the margin. */
    static Limit wallHit(Governor gov, Input input) {
        Limit slowest = new Limit(Double.POSITIVE_INFINITY, Double.NaN, null);
        for (String ray : RAYS) {
            Double hit = input.walls().get(ray);
            if (hit != null) {
                double speed = hit <= gov.bumperMargin() ? 0.0 : (hit - gov.bumperMargin()) / gov.stopTauS();
                if (speed < slowest.speed()) {
                    slowest = new Limit(speed, hit, ray);
                }
            }
        }
        return slowest;
    }

    /** The speed limit and the reason that sets it: ballast_blow, unloaded, then wall, then rising_ground, whichever is under cruise. */
    public static Decision decide(Governor gov, Input input) {
        if (input.launching() && (input.clearanceBelow() == null || input.clearanceBelow() < gov.launchClearance())) {
            return new Decision("ballast_blow", Double.NaN, null, 0.0);
        }
        for (double[] sample : input.samples()) {
            if (Double.isNaN(sample[1])) {
                return new Decision("unloaded", sample[0], null, 0.0);
            }
        }
        Limit wall = wallHit(gov, input);
        Limit rise = risingGround(gov, input);
        double speed = Math.min(gov.cruiseMps(), Math.min(wall.speed(), rise.speed()));
        if (wall.speed() < gov.cruiseMps()) {
            return new Decision("wall", wall.distance(), wall.ray(), speed);
        }
        if (rise.speed() < gov.cruiseMps()) {
            return new Decision("rising_ground", rise.distance(), null, speed);
        }
        return new Decision(null, Double.NaN, null, speed);
    }

    /**
     * One check, every check_every_ticks. The step drops at once to the one the limit allows, and climbs back one
     * step at a time, each after release_ticks of checks that allowed a higher one, so the sub cannot surge and
     * brake again every few seconds around a limit.
     */
    public static Step step(Governor gov, State state, Input input) {
        Decision decision = decide(gov, input);
        double allowed = gov.stepFor(decision.speedLimit());
        String reason = decision.reason() != null ? decision.reason() : state.reason();
        if (allowed < state.limit()) {
            return new Step(new State(allowed, decision.reason(), 0), decision);
        }
        if (allowed == state.limit()) {
            return new Step(allowed >= 1.0 ? State.CLEAR : new State(allowed, reason, 0), decision);
        }
        int waited = state.upTicks() + gov.checkEveryTicks();
        if (waited < gov.releaseTicks()) {
            return new Step(new State(state.limit(), reason, waited), decision);
        }
        double next = gov.stepAbove(state.limit());
        return new Step(next >= 1.0 ? State.CLEAR : new State(next, reason, 0), decision);
    }
}
