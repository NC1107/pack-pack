package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

import org.junit.jupiter.api.Test;

class AirlockRuleTest {

    @Test
    void aCardInAHandLetsAPlayerInFromTheSea() {
        assertEquals(AirlockRule.Outcome.ENTER, AirlockRule.outcome(true, true, true));
    }

    @Test
    void aCardOnlyCarriedIsToldToBeHeldAndNoCardIsToldItIsNeeded() {
        assertEquals(AirlockRule.Outcome.HOLD, AirlockRule.outcome(true, false, true));
        assertEquals(AirlockRule.Outcome.LOCKED, AirlockRule.outcome(true, false, false));
    }

    @Test
    void leavingNeedsNoCardWhateverIsHeld() {
        for (boolean holds : new boolean[] {false, true}) {
            for (boolean carries : new boolean[] {false, true}) {
                assertEquals(AirlockRule.Outcome.LEAVE, AirlockRule.outcome(false, holds, carries));
            }
        }
    }

    @Test
    void onlyEnteringAndLeavingMoveThePlayer() {
        assertTrue(AirlockRule.Outcome.ENTER.cycles());
        assertTrue(AirlockRule.Outcome.LEAVE.cycles());
        assertFalse(AirlockRule.Outcome.HOLD.cycles());
        assertFalse(AirlockRule.Outcome.LOCKED.cycles());
    }

    @Test
    void theHoldAndLockedMessagesAreDifferentLines() {
        assertNotEquals(AirlockRule.Outcome.HOLD.messageKey(), AirlockRule.Outcome.LOCKED.messageKey());
        assertEquals("message.packpack_tweaks.airlock.hold", AirlockRule.Outcome.HOLD.messageKey());
        assertEquals("message.packpack_tweaks.airlock.locked", AirlockRule.Outcome.LOCKED.messageKey());
    }
}
