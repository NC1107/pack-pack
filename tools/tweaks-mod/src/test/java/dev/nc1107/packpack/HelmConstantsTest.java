package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

import net.minecraft.nbt.CompoundTag;
import org.junit.jupiter.api.Test;

class HelmConstantsTest {

    @Test
    void theGovernorNumbersTheTelemetryNeedsAreThere() {
        assertTrue(HelmConstants.number("governor", "lookahead_s") > 0);
        assertTrue(HelmConstants.number("governor", "lookahead_min") <= HelmConstants.number("governor", "lookahead_max"));
        assertTrue(HelmConstants.number("governor", "step") > 0);
        assertEquals(5, HelmConstants.integer("governor", "columns"));
    }

    @Test
    void theKeycardCooldownIsTheSharedNumberAndCountsWholeSecondsUp() {
        assertEquals(HelmConstants.integer("chapter1", "keycard_cooldown_ticks"), KeycardPrinter.COOLDOWN_TICKS);
        long printed = 1000;
        long readyAt = printed + KeycardPrinter.COOLDOWN_TICKS;
        assertEquals(KeycardPrinter.COOLDOWN_TICKS / 20, KeycardPrinter.secondsUntilReady(printed, readyAt));
        assertEquals(1, KeycardPrinter.secondsUntilReady(readyAt - 1, readyAt));
        assertEquals(0, KeycardPrinter.secondsUntilReady(readyAt, readyAt));
        assertEquals(0, KeycardPrinter.secondsUntilReady(5, 0));
    }

    @Test
    void theKeycardCooldownIsKeptInTheTagThatDeathKeeps() {
        CompoundTag persisted = new CompoundTag();
        assertEquals(0, KeycardPrinter.readyAt(persisted));
        KeycardPrinter.startCooldown(persisted, 1234);
        assertEquals(1234 + KeycardPrinter.COOLDOWN_TICKS, KeycardPrinter.readyAt(persisted));
    }
}
