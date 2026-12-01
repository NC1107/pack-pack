package dev.nc1107.packpack;

import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

class ShipSenseWindowTest {
    private static final HelmLaws.Governor GOV = HelmLaws.Governor.load();

    @Test
    void theWindowIsTheCruiseSizedLookAheadInTheGovernorsSteps() {
        ShipSense.Window window = ShipSense.Window.of(GOV);
        assertEquals(GOV.step(), window.distances()[0], 1e-9);
        assertTrue(window.look() <= GOV.lookahead() + 1e-9);
        assertTrue(window.look() > GOV.lookahead() - GOV.step());
        for (int i = 1; i < window.distances().length; i++) {
            assertEquals(GOV.step(), window.distances()[i] - window.distances()[i - 1], 1e-9);
        }
    }

    @Test
    void theRaysReachFartherThanTheBumperDistanceByOneBlock() {
        assertEquals(GOV.bumperReach() + 1, ShipSense.Window.of(GOV).reach(), 1e-9);
    }

    @Test
    void theWindowDoesNotDependOnTheSpeedTheShipHolds() {
        double slow = ShipSense.Window.of(GOV).look();
        double again = ShipSense.Window.of(HelmLaws.Governor.load()).look();
        assertEquals(slow, again, 0.0);
        assertEquals(GOV.lookahead(), Math.min(GOV.lookaheadMax(), Math.max(GOV.lookaheadMin(), GOV.lookaheadS() * GOV.cruiseMps())), 1e-9);
    }
}
