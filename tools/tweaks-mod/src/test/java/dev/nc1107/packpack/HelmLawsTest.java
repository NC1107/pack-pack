package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import org.junit.jupiter.api.Test;

class HelmLawsTest {
    private static final HelmLaws.Yaw YAW = HelmLaws.Yaw.load();
    private static final HelmLaws.Depth DEPTH = HelmLaws.Depth.load();
    private static final HelmLaws.Governor GOV = HelmLaws.Governor.load();
    /** Sable steps physics twice a tick; the torque is applied as an impulse of tau * dt each step. */
    private static final double DT = 0.025;
    private static final double DRAG = 1.90;
    private static final double INERTIA = YAW.inertiaFallback();

    /** The yaw plant as measured: an impulse, then the angular velocity decays with the drag's time constant. */
    private static final class Plant {
        double psi;
        double omega;

        void step(double tau) {
            double u = omega + tau * DT / INERTIA;
            psi += u * (1 - Math.exp(-DRAG * DT)) / DRAG;
            omega = u * Math.exp(-DRAG * DT);
        }
    }

    private static double run(HelmLaws.YawServo servo, Plant plant, boolean port, boolean stbd, double seconds, double disturbance) {
        double peak = 0;
        for (int i = 0; i < Math.round(seconds / DT); i++) {
            double tau = servo.torque(port, stbd, plant.psi, plant.omega, INERTIA);
            assertTrue(Math.abs(tau) <= YAW.tauMax() + 1e-9, "the servo never asks for more than tau_max");
            plant.step(tau + disturbance);
            peak = Math.max(peak, Math.abs(plant.omega));
        }
        return peak;
    }

    @Test
    void portReachesTheTurnRateWithinTwoSeconds() {
        Plant plant = new Plant();
        run(new HelmLaws.YawServo(YAW), plant, true, false, 2.0, 0);
        assertEquals(YAW.omegaMax(), plant.omega, YAW.omegaMax() * 0.02);
        assertTrue(plant.psi > 0, "port turns counter-clockwise seen from above");
    }

    @Test
    void starboardIsTheMirrorOfPort() {
        Plant plant = new Plant();
        run(new HelmLaws.YawServo(YAW), plant, false, true, 2.0, 0);
        assertEquals(-YAW.omegaMax(), plant.omega, YAW.omegaMax() * 0.02);
    }

    @Test
    void theTurnRateIsTheLimitSteadyStateNotOneKStepShortOfIt() {
        Plant plant = new Plant();
        run(new HelmLaws.YawServo(YAW), plant, true, false, 6.0, 0);
        assertEquals(YAW.omegaMax(), plant.omega, 0.002);
    }

    @Test
    void releaseSettlesOnTheHeadingItHadWithUnderThreeDegreesOfOvershoot() {
        for (boolean port : new boolean[]{true, false}) {
            Plant plant = new Plant();
            HelmLaws.YawServo servo = new HelmLaws.YawServo(YAW);
            run(servo, plant, port, !port, 3.0, 0);
            double releasedAt = plant.psi;
            double overshoot = 0;
            double sign = port ? 1 : -1;
            for (int i = 0; i < Math.round(8.0 / DT); i++) {
                plant.step(servo.torque(false, false, plant.psi, plant.omega, INERTIA));
                overshoot = Math.max(overshoot, sign * (plant.psi - servo.heldPsi()));
            }
            double held = servo.heldPsi();
            assertTrue(Math.abs(held - releasedAt) < Math.toRadians(2.0), "it holds where the release left it, give or take the first step");
            assertTrue(Math.toDegrees(overshoot) < 3.0, "overshoot " + Math.toDegrees(overshoot));
            assertTrue(Math.abs(plant.omega) < Math.toRadians(1.0), "at rest after the release");
            assertTrue(Math.abs(plant.psi - held) < Math.toRadians(1.0));
        }
    }

    @Test
    void headingHoldCountersTheYawThrustCausesUnderWay() {
        // 0.526 deg/s of drift per m/s of speed, at 4.2 m/s, is held back by a steady torque of I * drag * omega.
        double drift = Math.toRadians(0.526 * 4.2);
        double disturbance = INERTIA * DRAG * drift;
        Plant plant = new Plant();
        HelmLaws.YawServo servo = new HelmLaws.YawServo(YAW);
        run(servo, plant, false, false, 30.0, disturbance);
        assertTrue(Math.abs(plant.psi) < Math.toRadians(3.0), "heading drift over 30 s: " + Math.toDegrees(plant.psi));
    }

    @Test
    void theHeldHeadingSurvivesTheCompassWrapAndASavedWorld() {
        HelmLaws.YawServo servo = new HelmLaws.YawServo(YAW);
        servo.restoreHold(Math.toRadians(179));
        servo.torque(false, false, Math.toRadians(-179), 0, INERTIA);
        assertEquals(Math.toRadians(-181), servo.heldPsi(), 1e-9, "the nearest turn to the remembered heading, across the wrap");
        assertNull(new HelmLaws.YawServo(YAW).heldPsi(), "no heading is held until the servo has run once");
    }

    @Test
    void theHeadingIsACompassBearingOfThePsi() {
        assertEquals(90.0, HelmReadout.headingOfPsi(-Math.PI / 2), 1e-9);
        assertEquals(270.0, HelmReadout.headingOfPsi(Math.PI / 2), 1e-9);
        assertEquals(0.0, HelmReadout.headingOfPsi(0), 1e-9);
    }

    // ---- depth ------------------------------------------------------------------------------------------

    private static final JsonObject CONSTANTS = constants();

    private static JsonObject constants() {
        try (var in = HelmLawsTest.class.getResourceAsStream("/packpack/helm_constants.json")) {
            return JsonParser.parseReader(new java.io.InputStreamReader(in, StandardCharsets.UTF_8)).getAsJsonObject();
        } catch (IOException e) {
            throw new java.io.UncheckedIOException(e);
        }
    }

    private static double depthKey(String key) {
        return CONSTANTS.getAsJsonObject("depth").get(key).getAsDouble();
    }

    /** The TargetDepth that puts the keel at keelY, from the computer's reference in the constants file. */
    private static int commandFor(double keelY) {
        return (int) Math.floor(depthKey("surface_y") - keelY - depthKey("keel_to_depth_ref") + 1e-6);
    }

    /** The shallowest TargetDepth that keeps a sail of this height under the ceiling. */
    private static int shallowestFor(double sailTop) {
        return (int) Math.ceil(depthKey("surface_y") - (depthKey("ceiling_y") - sailTop) - depthKey("keel_to_depth_ref") - 1e-6);
    }

    /** The keel height at a hover at a TargetDepth, from the computer's reference in the constants file. */
    private static double keelFor(int target) {
        return depthKey("surface_y") - target - depthKey("keel_to_depth_ref");
    }

    private static int deepestFor(double hullLimit) {
        return (int) Math.floor(hullLimit - depthKey("hull_margin") + 1e-6);
    }

    private static int within(int command, double sailTop, double hullLimit) {
        return Math.max(Math.min(command, deepestFor(hullLimit)), shallowestFor(sailTop));
    }

    private static int expectedFollow(double sailTop, double hullLimit, double floorTop, double clearance) {
        double held = Math.max(depthKey("clearance_min"), Math.min(depthKey("clearance_max"), clearance));
        return within(commandFor(Math.max(floorTop + held, floorTop + 3.0)), sailTop, hullLimit);
    }

    private static final double SAIL = 14;
    private static final double LIMIT = 400;
    private static final double[] FLOORS = {-400, -60, -13, 31, 120, 158, 170};
    private static final double[] CLEARANCES = {0, 4, 5, 10, 16, 40};

    @Test
    void theLaunchWriteLiftsTheKeelByTheDefaultClearanceOverTheFloor() {
        // Anchor for the flat start floor: floor(surface_y 186 - (-13 + clearance_default 5) - keel_to_depth_ref 4.58) = 189.
        // It moves with those three constants on purpose, so a retune shows up here.
        assertEquals(189, DEPTH.launchCommand(-13));
        for (double floor : FLOORS) {
            assertEquals(commandFor(floor + depthKey("clearance_default")), DEPTH.launchCommand(floor), "floor " + floor);
        }
    }

    @Test
    void followCommandIsTheKeelClearanceOverTheHighestFloorAheadInsideTheTwoClamps() {
        for (double floor : FLOORS) {
            for (double clearance : CLEARANCES) {
                assertEquals(expectedFollow(SAIL, LIMIT, floor, clearance), DEPTH.followCommand(SAIL, LIMIT, floor, clearance),
                        "floor " + floor + " clearance " + clearance);
            }
        }
        assertEquals(DEPTH.launchCommand(-13), DEPTH.followCommand(SAIL, LIMIT, -13, depthKey("clearance_default")),
                "on the flat start floor FOLLOW holds the depth the launch wrote");
    }

    @Test
    void followNeverLeavesLessThanThreeBlocksUnderTheKeelAndRaisesTheKeelOverARidge() {
        int flat = DEPTH.followCommand(SAIL, LIMIT, -13, depthKey("clearance_default"));
        int ridge = DEPTH.followCommand(SAIL, LIMIT, 31, depthKey("clearance_default"));
        assertTrue(ridge < flat, "a ridge asks for a shallower depth");
        assertTrue(keelFor(ridge) >= 31 + depthKey("clearance_default") - 1, "the keel clears a ridge to y 31 by the clearance, to the metre");
        int thin = DEPTH.followCommand(SAIL, LIMIT, -13, 0);
        assertEquals(DEPTH.followCommand(SAIL, LIMIT, -13, depthKey("clearance_min")), thin, "a clearance under the minimum is the minimum");
        assertTrue(keelFor(thin) >= -13 + 3);
    }

    @Test
    void literalAnchorsForARidgeAndTheTwoClamps() {
        // A ridge to surface 31 with the default clearance: keel 36, so floor(186 - 36 - 4.58) = 145.
        assertEquals(145, DEPTH.followCommand(SAIL, LIMIT, 31, 5));
        // A surface of 170 would put the keel at 175, which is 6 m down, but the 14 high sail must stay under y 176: 20 is the shallowest.
        assertEquals(20, DEPTH.followCommand(SAIL, LIMIT, 170, 5));
        // A floor 400 under the surface asks for 576 m, and the 400 m hull less the 10 m margin caps it at 390.
        assertEquals(390, DEPTH.followCommand(SAIL, LIMIT, -400, 5));
    }

    @Test
    void theSailStaysUnderTheCeilingAndTheHullInsideItsRatedDepth() {
        for (double floor : FLOORS) {
            int command = DEPTH.followCommand(SAIL, LIMIT, floor, 16);
            double keel = keelFor(command);
            assertTrue(keel + SAIL <= depthKey("ceiling_y") + 1e-9, "sail top " + (keel + SAIL) + " for floor " + floor);
            assertTrue(command <= LIMIT - depthKey("hull_margin"));
        }
        assertEquals(deepestFor(LIMIT), DEPTH.followCommand(SAIL, LIMIT, -400, 5), "the hull's rated depth less the margin caps it below");
        assertEquals(shallowestFor(SAIL), DEPTH.followCommand(SAIL, LIMIT, 170, 5), "the sail ceiling caps it above");
    }

    @Test
    void aShallowerRatedHullLowersTheDeepestCommand() {
        assertEquals(deepestFor(260), DEPTH.followCommand(SAIL, 260, -400, 5));
        assertEquals(deepestFor(260), DEPTH.holdCommand(SAIL, 260, 900));
    }

    @Test
    void holdKeepsADepthAndIgnoresTheFloor() {
        for (double depth : new double[]{3, 60, 120, 189, 389.5, 900}) {
            assertEquals(within((int) Math.floor(depth + 1e-6), SAIL, LIMIT), DEPTH.holdCommand(SAIL, LIMIT, depth), "depth " + depth);
        }
        assertEquals(120, DEPTH.holdCommand(SAIL, LIMIT, 120));
        assertEquals(shallowestFor(SAIL), DEPTH.holdCommand(SAIL, LIMIT, 3), "the sail ceiling still applies");
        assertEquals(deepestFor(LIMIT), DEPTH.holdCommand(SAIL, LIMIT, 900), "and so does the hull's rated depth");
    }

    @Test
    void theHelmWritesOnlyForAMoveOfTheNudgeOrMore() {
        int nudge = (int) depthKey("nudge_m");
        assertTrue(DEPTH.shouldWrite(null, 100));
        assertFalse(DEPTH.shouldWrite(100, 100));
        assertTrue(DEPTH.shouldWrite(100, 100 + nudge));
        assertTrue(DEPTH.shouldWrite(100, 100 - nudge));
    }

    @Test
    void theDepthOfTheKeelRoundTripsThroughTheComputersReference() {
        int target = 189;
        double keel = depthKey("surface_y") - target - depthKey("keel_to_depth_ref");
        assertEquals(keel, keelFor(target), 1e-9);
        assertEquals(target, DEPTH.keelToDepth(keelFor(target)), 1e-9);
        assertEquals(target, DEPTH.depthCommand(keelFor(target)), "an exact depth is not rounded down a metre by float error");
    }

    @Test
    void theDomeBearingIsACompassBearing() {
        assertEquals(102, HelmReadout.bearing(0, 0, 575, 127));
        assertEquals(0, HelmReadout.bearing(0, 0, 0, -10));
        assertEquals(90, HelmReadout.bearing(0, 0, 10, 0));
        assertEquals(180, HelmReadout.bearing(0, 0, 0, 10));
        assertEquals(270, HelmReadout.bearing(0, 0, -10, 0));
        assertEquals("stop", HelmReadout.order(true, true));
        assertEquals("ahead", HelmReadout.order(true, false));
        assertEquals("governor_off", HelmReadout.governorKey(false, 0.0, "wall", false));
        assertEquals("governed.wall", HelmReadout.governorKey(true, 0.0, "wall", true));
        assertEquals("ballast_blow", HelmReadout.governorKey(true, 0.0, "ballast_blow", true));
        assertEquals("limited.rising_ground", HelmReadout.governorKey(true, 0.25, "rising_ground", true));
        assertEquals("governor_clear", HelmReadout.governorKey(true, 1.0, null, false));
    }

    @Test
    void heldForRisingGroundInFollowSaysSheIsClimbingNotToSwitchFollowOn() {
        // The helmsman run: FOLLOW on, held for rising ground, and the line said "switch Follow on".
        assertEquals("governed.rising_ground_follow", HelmReadout.governorKey(true, 0.0, "rising_ground", true));
        assertEquals("governed.rising_ground", HelmReadout.governorKey(true, 0.0, "rising_ground", false));
    }

    @Test
    void aSubRestingOnTheFloorReadsKeelZeroNotMinusZero() {
        // The second helmsman run: HOLD over the floor, and the readout said "KEEL -0.0".
        assertEquals("0.0", HelmReadout.keel(-0.04));
        assertEquals("0.0", HelmReadout.keel(-0.7));
        assertEquals("5.2", HelmReadout.keel(5.2));
        assertEquals("--", HelmReadout.keel(Double.NaN));
    }

    @Test
    void theGovernorNamesTheWayTheSubIsDriven() {
        // The helmsman run: ASTERN latched, and the line said "Rising ground ahead".
        assertEquals("toward.astern", HelmReadout.toward("astern"));
        assertEquals("toward.ahead", HelmReadout.toward("ahead"));
        assertEquals("toward.ahead", HelmReadout.toward("stop"));
    }

    // ---- the governor -----------------------------------------------------------------------------------

    private static JsonObject fixture(String name) throws IOException {
        String dir = System.getProperty("packpack.e2eFixtures");
        assertTrue(dir != null, "build.gradle sets packpack.e2eFixtures to tests/e2e/fixtures");
        return JsonParser.parseString(Files.readString(Path.of(dir, name), StandardCharsets.UTF_8)).getAsJsonObject();
    }

    private static String reasonOf(JsonElement element) {
        return element == null || element.isJsonNull() ? null : element.getAsString();
    }

    @Test
    void everyGovernorCaseTheEngineSimulatorPassesPassesHere() throws IOException {
        int run = 0;
        for (JsonElement element : fixture("governor_cases.json").getAsJsonArray("cases")) {
            JsonObject c = element.getAsJsonObject();
            String name = c.get("name").getAsString();
            JsonObject start = c.getAsJsonObject("state");
            HelmLaws.State state = new HelmLaws.State(start.get("limit").getAsDouble(), reasonOf(start.get("reason")),
                    start.get("up_ticks").getAsInt());
            JsonObject in = c.getAsJsonObject("input");
            List<double[]> samples = new ArrayList<>();
            for (JsonElement sample : in.getAsJsonArray("samples")) {
                JsonElement surface = sample.getAsJsonArray().get(1);
                samples.add(new double[]{sample.getAsJsonArray().get(0).getAsDouble(),
                        surface.isJsonNull() ? Double.NaN : surface.getAsDouble()});
            }
            Map<String, Double> walls = new HashMap<>();
            for (Map.Entry<String, JsonElement> wall : in.getAsJsonObject("walls").entrySet()) {
                walls.put(wall.getKey(), wall.getValue().isJsonNull() ? null : wall.getValue().getAsDouble());
            }
            boolean launching = in.has("launching") && in.get("launching").getAsBoolean();
            Double below = in.has("clearance_below") ? in.get("clearance_below").getAsDouble() : null;
            HelmLaws.Input input = new HelmLaws.Input(in.get("keel").getAsDouble(), samples, walls, launching, below);

            HelmLaws.State after = HelmLaws.step(GOV, state, input).state();

            JsonObject expect = c.getAsJsonObject("expect");
            assertEquals(expect.get("limit").getAsDouble(), after.limit(), 1e-12, name + ": limit");
            assertEquals(reasonOf(expect.get("reason")), after.reason(), name + ": reason");
            assertEquals(expect.get("up_ticks").getAsInt(), after.upTicks(), name + ": up_ticks");
            run++;
        }
        assertTrue(run >= 25, "the fixture's cases ran: " + run);
    }

    private static HelmLaws.Input quiet(Map<String, Double> walls, boolean launching, Double below, double surface) {
        return new HelmLaws.Input(-10, List.of(new double[]{2, surface}), walls, launching, below);
    }

    private static final HelmLaws.Input OPEN = quiet(Map.of(), false, 5.0, -13);

    @Test
    void theReasonsWinInTheOrderBallastUnloadedWallRising() {
        Map<String, Double> wall = Map.of("centre", 3.0);
        assertEquals("ballast_blow", HelmLaws.decide(GOV, quiet(wall, true, 1.0, Double.NaN)).reason());
        assertEquals("unloaded", HelmLaws.decide(GOV, quiet(wall, false, 5.0, Double.NaN)).reason());
        assertEquals("wall", HelmLaws.decide(GOV, quiet(wall, false, 5.0, 0.0)).reason());
        assertEquals("rising_ground", HelmLaws.decide(GOV, quiet(Map.of(), false, 5.0, 0.0)).reason());
        assertNull(HelmLaws.decide(GOV, OPEN).reason());
        assertEquals(HelmLaws.REASONS, List.of("ballast_blow", "unloaded", "wall", "rising_ground"));
    }

    @Test
    void theLookAheadAndTheBumpersReachAreSizedForCruiseWhateverTheSpeedNow() {
        assertEquals(4.2 * 10.0, GOV.lookahead(), 1e-9);
        assertEquals(4.2 * 0.7 + 3.0, GOV.bumperReach(), 1e-9);
    }

    @Test
    void aWallLimitsTheSpeedToWhatStopsShortOfItsMargin() {
        double hit = 4.0;
        HelmLaws.Decision decision = HelmLaws.decide(GOV, quiet(Map.of("port", hit), false, 5.0, -13));
        assertEquals((hit - GOV.bumperMargin()) / GOV.stopTauS(), decision.speedLimit(), 1e-12);
        assertEquals("port", decision.obstacleRay());
        assertEquals(0.0, HelmLaws.decide(GOV, quiet(Map.of("port", GOV.bumperMargin()), false, 5.0, -13)).speedLimit(),
                "a wall inside the margin allows no speed at all");
        assertNull(HelmLaws.decide(GOV, quiet(Map.of("port", GOV.bumperReach() + 0.1), false, 5.0, -13)).reason(),
                "a wall beyond the reach of a stop from cruise does not limit");
    }

    @Test
    void aRiseLimitsTheSpeedToWhatArrivesAfterTheDepthServoHasLiftedTheKeel() {
        double distance = 20;
        double surface = -11;
        double need = surface + GOV.cMin() - (-10);
        HelmLaws.Decision decision = HelmLaws.decide(GOV, new HelmLaws.Input(-10, List.of(new double[]{distance, surface}), Map.of(), false, 5.0));
        assertEquals(distance / (GOV.lagS() + need / GOV.vyClimb()), decision.speedLimit(), 1e-12);
        assertEquals(distance, decision.obstacleDistance());
    }

    @Test
    void theDriveStepsAreFullHalfQuarterEighthAndTheBrakeUnderThat() {
        assertEquals(List.of(0.0, 0.125, 0.25, 0.5, 1.0), HelmLaws.STEPS);
        double cruise = GOV.cruiseMps();
        assertEquals(1.0, GOV.stepFor(cruise));
        assertEquals(0.5, GOV.stepFor(cruise / 2));
        assertEquals(0.5, GOV.stepFor(cruise / 2 + 0.3), "a limit between two steps takes the lower");
        assertEquals(0.25, GOV.stepFor(cruise / 4));
        assertEquals(0.125, GOV.stepFor(cruise / 8));
        assertEquals(0.0, GOV.stepFor(cruise / 8 - 0.001));
    }

    @Test
    void theStepClimbsBackOneStepAtATimeAfterTwoChecksEach() {
        HelmLaws.State state = new HelmLaws.State(0.0, "wall", 0);
        List<Double> seen = new ArrayList<>(List.of(0.0));
        int checks = 0;
        while (state.limiting()) {
            state = HelmLaws.step(GOV, state, OPEN).state();
            checks++;
            if (seen.get(seen.size() - 1) != state.limit()) {
                seen.add(state.limit());
            }
            assertTrue(checks < 40);
        }
        assertEquals(List.of(0.0, 0.125, 0.25, 0.5, 1.0), seen);
        assertEquals(4 * (int) Math.ceil((double) GOV.releaseTicks() / GOV.checkEveryTicks()), checks);
    }

    @Test
    void aLimitThatAllowsTheHigherStepOnlyEveryOtherCheckNeverClimbs() {
        HelmLaws.Input low = quiet(Map.of("centre", 4.0), false, 5.0, -13);
        HelmLaws.State state = new HelmLaws.State(0.25, "wall", 0);
        for (int i = 0; i < 40; i++) {
            state = HelmLaws.step(GOV, state, i % 2 == 0 ? OPEN : low).state();
            assertEquals(0.25, state.limit(), "check " + i);
        }
    }

    @Test
    void aTighterLimitDropsTheStepAtOnceWhateverTheCount() {
        HelmLaws.State state = new HelmLaws.State(0.5, "rising_ground", 10);
        HelmLaws.State after = HelmLaws.step(GOV, state, quiet(Map.of("centre", 3.0), false, 5.0, -13)).state();
        assertEquals(0.0, after.limit());
        assertTrue(after.braking());
        assertEquals("wall", after.reason());
        assertEquals(0, after.upTicks());
    }

    @Test
    void aReloadedHelmUnderAStepKeepsItsGovernorOnWhileTheLeverIsNotYetHeard() {
        HelmLaws.State stepped = new HelmLaws.State(0.125, "ballast_blow", 0);
        assertTrue(HelmLaws.governorSwitch(true, false, true, stepped));
        assertTrue(HelmLaws.governorSwitch(true, false, true, new HelmLaws.State(0.0, "wall", 0)));
    }

    @Test
    void theLeverIsHeardOnceTheHelmHasSettledOrWhenNothingIsLimited() {
        HelmLaws.State stepped = new HelmLaws.State(0.5, "rising_ground", 0);
        assertFalse(HelmLaws.governorSwitch(true, false, false, stepped));
        assertFalse(HelmLaws.governorSwitch(true, false, true, HelmLaws.State.CLEAR));
        assertTrue(HelmLaws.governorSwitch(false, true, false, stepped));
        assertTrue(HelmLaws.governorSwitch(false, true, false, HelmLaws.State.CLEAR));
    }
}
