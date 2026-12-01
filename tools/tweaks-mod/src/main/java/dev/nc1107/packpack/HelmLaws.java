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

        /** Keel height for a depth as the onboard computer shows it (metres below the surface). */
        public double depthToKeel(double depthM) {
            return surfaceY - depthM - keelToDepthRef;
        }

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
         * FOLLOW: the keel height that clears the highest floor surface under and ahead of the hull. The floor
         * clamp (3 blocks) applies here only; the sail ceiling and the hull's rated depth cap how far up or down it goes.
         */
        public double followTarget(double sailTop, double hullLimit, double floorMax, double clearance) {
            double target = Math.max(floorMax + clampClearance(clearance), floorMax + 3.0);
            target = Math.max(target, depthToKeel(deepestDepth(hullLimit)));
            return Math.min(target, ceilingY - sailTop);
        }

        /** HOLD: the captured keel height, kept inside the sail ceiling and the hull's rated depth. */
        public double holdTarget(double sailTop, double hullLimit, double heldKeel) {
            double target = Math.max(heldKeel, depthToKeel(deepestDepth(hullLimit)));
            return Math.min(target, ceilingY - sailTop);
        }

        /** HOLD's depth in metres, kept inside the same two clamps. */
        public double holdDepth(double sailTop, double hullLimit, double depthM) {
            return clamp(depthM, shallowestDepth(sailTop), deepestDepth(hullLimit));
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

    public record Governor(double lookaheadS, double lookaheadMin, double lookaheadMax, double step, int columns, double cMin,
                           double vyClimb, double lagS, double stopTauS, double bumperMargin, int releaseTicks,
                           double launchClearance, int checkEveryTicks) {
        public static Governor load() {
            return new Governor(HelmConstants.number("governor", "lookahead_s"), HelmConstants.number("governor", "lookahead_min"),
                    HelmConstants.number("governor", "lookahead_max"), HelmConstants.number("governor", "step"),
                    HelmConstants.integer("governor", "columns"), HelmConstants.number("governor", "c_min"),
                    HelmConstants.number("governor", "vy_climb"), HelmConstants.number("governor", "lag_s"),
                    HelmConstants.number("governor", "stop_tau_s"), HelmConstants.number("governor", "bumper_margin"),
                    HelmConstants.integer("governor", "release_ticks"), HelmConstants.number("governor", "launch_clearance"),
                    HelmConstants.integer("governor", "check_every_ticks"));
        }

        public double lookahead(double vH) {
            return clamp(lookaheadS * vH, lookaheadMin, lookaheadMax);
        }

        /** How far ahead of the bow a ray hit counts: the distance the sub needs to stop, plus the margin. */
        public double bumperReach(double vH) {
            return vH * stopTauS + bumperMargin;
        }
    }

    /**
     * What one governor check sees. samples are (distance from the bow, highest floor surface across the beam)
     * pairs along the velocity, NaN where a chunk is not loaded; walls maps a ray name to the distance of its first
     * hit, absent or null for none.
     */
    public record Input(double keel, double vH, List<double[]> samples, Map<String, Double> walls, boolean launching,
                        Double clearanceBelow) {
    }

    public record State(boolean braking, String reason, int clearTicks) {
        public static final State CLEAR = new State(false, null, 0);
    }

    /** Why the governor brakes, and what for: the distance of the sample or ray that did it. */
    public record Decision(String reason, double obstacleDistance, String obstacleRay) {
        static final Decision NONE = new Decision(null, Double.NaN, null);
    }

    public record Step(State state, Decision decision) {
    }

    /** G1: the first sample ahead that needs a climb the sub cannot make before it gets there. */
    static Decision risingGround(Governor gov, Input input) {
        double v = Math.max(input.vH(), V_FLOOR);
        for (double[] sample : input.samples()) {
            double need = sample[1] + gov.cMin() - input.keel();
            if (need > 0 && need > gov.vyClimb() * (sample[0] / v - gov.lagS())) {
                return new Decision("rising_ground", sample[0], null);
            }
        }
        return Decision.NONE;
    }

    /** G2: a bumper ray that hits inside the distance the sub needs to stop. */
    static Decision wallHit(Governor gov, Input input) {
        double reach = gov.bumperReach(input.vH());
        for (String ray : RAYS) {
            Double hit = input.walls().get(ray);
            if (hit != null && hit <= reach) {
                return new Decision("wall", hit, ray);
            }
        }
        return Decision.NONE;
    }

    public static Decision decide(Governor gov, Input input) {
        if (input.launching() && (input.clearanceBelow() == null || input.clearanceBelow() < gov.launchClearance())) {
            return new Decision("ballast_blow", Double.NaN, null);
        }
        for (double[] sample : input.samples()) {
            if (Double.isNaN(sample[1])) {
                return new Decision("unloaded", sample[0], null);
            }
        }
        Decision wall = wallHit(gov, input);
        if (wall.reason() != null) {
            return wall;
        }
        return risingGround(gov, input);
    }

    /** One check, every check_every_ticks. A brake is held until release_ticks have passed clear. */
    public static Step step(Governor gov, State state, Input input) {
        Decision decision = decide(gov, input);
        if (decision.reason() != null) {
            return new Step(new State(true, decision.reason(), 0), decision);
        }
        if (!state.braking()) {
            return new Step(State.CLEAR, decision);
        }
        int clear = state.clearTicks() + gov.checkEveryTicks();
        return new Step(clear >= gov.releaseTicks() ? State.CLEAR : new State(true, state.reason(), clear), decision);
    }
}
