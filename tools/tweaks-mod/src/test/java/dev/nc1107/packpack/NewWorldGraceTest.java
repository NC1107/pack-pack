package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import net.minecraft.resources.ResourceLocation;
import org.junit.jupiter.api.Test;

class NewWorldGraceTest {
    private static final ResourceLocation DROWNING = ResourceLocation.withDefaultNamespace("drown");
    private static final ResourceLocation KILL = ResourceLocation.withDefaultNamespace("generic_kill");

    @Test
    void aPlayerNotPlacedYetIsHeldOffTheCrushAndEveryOtherHitAPersonCanSurvive() {
        assertTrue(NewWorldGrace.holdsOff(LaunchGrace.CRUSHED, false, 2, false), "the crush 0.1 s after a singleplayer world's first join");
        assertTrue(NewWorldGrace.holdsOff(LaunchGrace.PRESSURE, false, 0, false));
        assertTrue(NewWorldGrace.holdsOff(DROWNING, false, 400, false), "the build can take longer than the air lasts");
    }

    @Test
    void deepSeasPressureIsHeldOffWhateverItsDamageTypeIsTaggedAs() {
        assertTrue(NewWorldGrace.holdsOff(LaunchGrace.CRUSHED, false, 2, true), "it kills through invulnerability");
    }

    @Test
    void aPlacedPlayerIsOnTheirOwn() {
        assertFalse(NewWorldGrace.holdsOff(LaunchGrace.CRUSHED, true, 2, false));
        assertFalse(NewWorldGrace.holdsOff(DROWNING, true, 2, false));
    }

    @Test
    void theCoverEndsAfterThreeMinutesForAWorldThatNeverPlacesAnyone() {
        assertTrue(NewWorldGrace.holdsOff(LaunchGrace.CRUSHED, false, NewWorldGrace.MAX_TICKS, false));
        assertFalse(NewWorldGrace.holdsOff(LaunchGrace.CRUSHED, false, NewWorldGrace.MAX_TICKS + 1, false));
    }

    @Test
    void killCommandsAndTheVoidStillWork() {
        assertFalse(NewWorldGrace.holdsOff(KILL, false, 2, true));
    }

    @Test
    void theTagIsTheOneThePlacementFunctionWrites() {
        assertEquals("packpack_started", NewWorldGrace.PLACED_TAG);
    }
}
