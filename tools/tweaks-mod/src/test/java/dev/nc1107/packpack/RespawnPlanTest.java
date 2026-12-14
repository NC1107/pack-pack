package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import dev.nc1107.packpack.RespawnPlan.Choice;
import org.junit.jupiter.api.Test;

class RespawnPlanTest {
    private static Choice choose(boolean endFight, boolean water, boolean dome, boolean wakeStands) {
        return RespawnPlan.choose(endFight, water, false, false, dome, wakeStands);
    }

    private static Choice chooseWithSub(boolean endFight, boolean water, boolean dome, boolean wakeStands) {
        return RespawnPlan.choose(endFight, water, false, true, dome, wakeStands);
    }

    @Test
    void aRespawnInDryAirIsLeftAlone() {
        assertEquals(Choice.STAY, choose(false, false, false, true));
        assertEquals(Choice.STAY, choose(false, false, true, false));
    }

    @Test
    void waterAtTheEyesSendsAPlayerWhoHasNotReachedADomeToTheCrashScar() {
        assertEquals(Choice.WAKE, choose(false, true, false, true));
    }

    @Test
    void aPlayerWhoReachedADomeGoesToADomeEvenWhenTheCrashScarHasGround() {
        assertEquals(Choice.DOME, choose(false, true, true, true));
    }

    @Test
    void aCrashScarWithNoGroundSendsEveryoneToADome() {
        assertEquals(Choice.DOME, choose(false, true, false, false));
        assertEquals(Choice.DOME, choose(false, true, true, false));
    }

    @Test
    void theEndFightReturnIsNeverMoved() {
        assertEquals(Choice.STAY, choose(true, true, false, true));
        assertEquals(Choice.STAY, choose(true, true, true, false));
        assertEquals(Choice.STAY, chooseWithSub(true, true, true, true));
    }

    /** Nick's 0.34.0 playtest: he sailed to the first dome, died outside it with the sub moored there, and was sent 1049 blocks away. */
    @Test
    void aPlayerWhoSailedToADomeAndDiedBesideTheSubWakesInTheSubNotInADome() {
        assertEquals(Choice.DOME, choose(false, true, true, true), "what 0.34.0 did");
        assertEquals(Choice.SUB, chooseWithSub(false, true, true, true));
    }

    @Test
    void aSubThatCanBeBoardedComesBeforeTheCrashScarAndTheDomeWhateverThePlayerHasDone() {
        for (boolean dome : new boolean[]{false, true}) {
            for (boolean wakeStands : new boolean[]{false, true}) {
                assertEquals(Choice.SUB, chooseWithSub(false, true, dome, wakeStands));
            }
        }
    }

    @Test
    void aPlayerOnDryLandIsLeftAloneEvenWithABoardableSub() {
        assertEquals(Choice.STAY, chooseWithSub(false, false, true, true));
    }

    /** The cabin respawn stuck in a dome: a death set the dome as a forced spawn, and later deaths read it as dry and stayed. */
    @Test
    void aForcedDomeSpotNeverKeepsAPlayerOutOfABoardableCabin() {
        assertEquals(Choice.SUB, RespawnPlan.choose(false, false, true, true, true, true));
        assertEquals(Choice.STAY, RespawnPlan.choose(false, false, true, false, true, true), "a dry dome with no sub is fine");
        assertEquals(Choice.DOME, RespawnPlan.choose(false, true, true, false, true, true), "a flooded dome spot still moves them");
    }

    @Test
    void floodedThenRestoredAndDeathsAreDecidedFreshEachTime() {
        assertEquals(Choice.DOME, RespawnPlan.choose(false, true, false, false, true, false), "first death, sub flooded");
        assertEquals(Choice.SUB, RespawnPlan.choose(false, true, false, true, true, false), "second death, sub restored");
        assertEquals(Choice.SUB, RespawnPlan.choose(false, false, true, true, true, false), "same, from a legacy forced dome spot");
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
