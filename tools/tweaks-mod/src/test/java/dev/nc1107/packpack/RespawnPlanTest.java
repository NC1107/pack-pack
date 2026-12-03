package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import dev.nc1107.packpack.RespawnPlan.Choice;
import org.junit.jupiter.api.Test;

class RespawnPlanTest {
    private static Choice choose(boolean endFight, boolean water, boolean dome, boolean podDry) {
        return RespawnPlan.choose(endFight, water, dome, podDry);
    }

    @Test
    void aRespawnInDryAirIsLeftAlone() {
        assertEquals(Choice.STAY, choose(false, false, false, true));
        assertEquals(Choice.STAY, choose(false, false, true, false));
    }

    @Test
    void waterAtTheEyesSendsAPlayerWhoHasNotReachedADomeToThePod() {
        assertEquals(Choice.POD, choose(false, true, false, true));
    }

    @Test
    void aPlayerWhoReachedADomeGoesToADomeEvenWhenThePodIsDry() {
        assertEquals(Choice.DOME, choose(false, true, true, true));
    }

    @Test
    void aFloodedPodSendsEveryoneToADome() {
        assertEquals(Choice.DOME, choose(false, true, false, false));
        assertEquals(Choice.DOME, choose(false, true, true, false));
    }

    @Test
    void theEndFightReturnIsNeverMoved() {
        assertEquals(Choice.STAY, choose(true, true, false, true));
        assertEquals(Choice.STAY, choose(true, true, true, false));
    }

    @Test
    void aBedThatStandsIsTheirOwnSpawn() {
        assertTrue(RespawnPlan.ownSpawn(true, false, false));
    }

    @Test
    void aBedThatIsGoneIsNotAnOwnSpawnWhateverTheOldPlayerRemembers() {
        assertFalse(RespawnPlan.ownSpawn(true, false, true));
    }

    @Test
    void theWorldSpawnAndTheForcedDomeSpotAreNotTheirOwn() {
        assertFalse(RespawnPlan.ownSpawn(false, false, false));
        assertFalse(RespawnPlan.ownSpawn(true, true, false));
        assertFalse(RespawnPlan.ownSpawn(true, true, true));
    }

    @Test
    void aPlayerAtTheDecidedSpotHasLanded() {
        double[] spot = {-18.5, -12.0, 0.5};
        assertTrue(RespawnPlan.landedAt(true, spot, new double[]{-18.5, -12.0, 0.5}));
        assertTrue(RespawnPlan.landedAt(true, spot, new double[]{-18.0, -12.0, 0.9}));
    }

    @Test
    void aPlayerLeftAtTheWorldSpawnOrInAnotherLevelHasNot() {
        double[] spot = {-18.5, -12.0, 0.5};
        assertFalse(RespawnPlan.landedAt(true, spot, new double[]{0.5, -13.0, 0.5}));
        assertFalse(RespawnPlan.landedAt(false, spot, spot));
    }
}
