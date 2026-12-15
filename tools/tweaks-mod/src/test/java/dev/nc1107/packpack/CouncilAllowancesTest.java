package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertSame;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.util.UUID;
import net.minecraft.nbt.CompoundTag;
import net.minecraft.nbt.ListTag;
import org.junit.jupiter.api.Test;

class CouncilAllowancesTest {
    private static final UUID ANNA = UUID.fromString("00000000-0000-0000-0000-00000000000a");
    private static final UUID BEN = UUID.fromString("00000000-0000-0000-0000-00000000000b");
    private static final long DOME = 77L;
    private static final long OTHER_DOME = 78L;

    @Test
    void eachPlayerHasAnAllowanceOfTheirOwnAtATerminal() {
        CouncilAllowances allowances = new CouncilAllowances();
        for (int i = 0; i < CouncilRules.FILLS; i++) {
            allowances.of(DOME, ANNA, 3).fill(0);
        }
        assertFalse(allowances.of(DOME, ANNA, 3).canFill(0));
        assertTrue(allowances.of(DOME, BEN, 3).canFill(0));
    }

    @Test
    void aSecondTerminalHasItsOwnAllowanceForTheSamePlayer() {
        CouncilAllowances allowances = new CouncilAllowances();
        CouncilRules.Ware limited = CouncilRules.WARES.stream().filter(w -> w.limit() == 1).findFirst().orElseThrow();
        allowances.of(DOME, ANNA, 3).buy(limited.key());
        assertFalse(allowances.of(DOME, ANNA, 3).canBuy(limited));
        assertTrue(allowances.of(OTHER_DOME, ANNA, 3).canBuy(limited));
    }

    @Test
    void theSameLedgerComesBackWithinADay() {
        CouncilAllowances allowances = new CouncilAllowances();
        assertSame(allowances.of(DOME, ANNA, 3), allowances.of(DOME, ANNA, 3));
    }

    @Test
    void aNewDayDropsTheAllowancesOfThePastAndKeepsNothingBehind() {
        CouncilAllowances allowances = new CouncilAllowances();
        for (long terminal = 0; terminal < 50; terminal++) {
            allowances.of(terminal, ANNA, 3).fill(0);
            allowances.of(terminal, BEN, 3).fill(0);
        }
        assertEquals(100, allowances.size());
        allowances.of(DOME, ANNA, 4).fill(0);
        assertEquals(1, allowances.size());
        assertTrue(allowances.of(DOME, BEN, 4).canFill(0));
    }

    @Test
    void anAllowanceThatTookNothingIsNotKept() {
        CouncilAllowances allowances = new CouncilAllowances();
        allowances.of(DOME, ANNA, 3);
        allowances.of(DOME, BEN, 3).fill(2);
        assertEquals(1, allowances.kept().size());
    }

    @Test
    void theSavedAllowancesComeBackAsTheyWereWritten() {
        CouncilBoard written = new CouncilBoard();
        CouncilRules.Ledger ledger = written.allowances().of(DOME, ANNA, 9);
        ledger.fill(0);
        ledger.fill(3);
        ledger.fill(3);
        ledger.buy("hull");
        written.allowances().of(DOME, BEN, 9).fill(1);
        CouncilBoard read = CouncilBoard.load(written.save(new CompoundTag(), null), null);
        CouncilRules.Ledger again = read.allowances().of(DOME, ANNA, 9);
        assertEquals(1, again.filled(0));
        assertEquals(2, again.filled(3));
        assertEquals(0, again.filled(1));
        assertEquals(1, again.bought("hull"));
        assertEquals(1, read.allowances().of(DOME, BEN, 9).filled(1));
    }

    @Test
    void aWorldSavedBeforeTheAllowancesLoadsAndStartsThemFresh() {
        CompoundTag old = new CompoundTag();
        old.putLong("shift", 4);
        ListTag terminals = new ListTag();
        CompoundTag shared = new CompoundTag();
        shared.putLong("pos", DOME);
        shared.putLong("epoch", 9);
        shared.putIntArray("filled", new int[]{2, 0, 0, 0});
        CompoundTag bought = new CompoundTag();
        bought.putInt("hull", 4);
        shared.put("bought", bought);
        terminals.add(shared);
        old.put("terminals", terminals);
        CouncilBoard read = CouncilBoard.load(old, null);
        assertTrue(read.allowances().of(DOME, ANNA, 9).canFill(0));
        assertEquals(0, read.allowances().of(DOME, ANNA, 9).bought("hull"));
        assertFalse(read.save(new CompoundTag(), null).contains("terminals"));
    }
}
