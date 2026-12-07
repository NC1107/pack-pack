package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import org.junit.jupiter.api.Test;

class SeaweedParticlesTest {

    @Test
    void openWaterKeepsEverySpeck() {
        assertTrue(SeaweedParticles.keeps(false, 0.0));
        assertTrue(SeaweedParticles.keeps(false, 0.99));
    }

    @Test
    void nextToSeaweedOnlyTheKeptShareSurvives() {
        assertTrue(SeaweedParticles.keeps(true, SeaweedParticles.KEEP - 0.01));
        assertFalse(SeaweedParticles.keeps(true, SeaweedParticles.KEEP));
        assertFalse(SeaweedParticles.keeps(true, 0.99));
    }

    @Test
    void someAmbienceIsKept() {
        assertTrue(SeaweedParticles.KEEP >= 0.25 && SeaweedParticles.KEEP <= 0.4);
    }
}
