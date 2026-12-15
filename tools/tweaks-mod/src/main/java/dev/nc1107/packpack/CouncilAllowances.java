package dev.nc1107.packpack;

import java.util.HashMap;
import java.util.Map;
import java.util.UUID;

/**
 * What every player has taken from every terminal today, with no game objects in it so the keeping and the pruning are
 * unit tested. An allowance belongs to one player at one terminal ({@link Key}); the requests that are up are the dome's
 * and are not kept here. An allowance of a past day is no longer worth anything, so it is dropped as the first look of a
 * new day goes by, and one that has taken nothing is never kept.
 */
final class CouncilAllowances {
    record Key(long terminal, UUID player) {
    }

    private final Map<Key, CouncilRules.Ledger> ledgers = new HashMap<>();
    private long prunedOn = Long.MIN_VALUE;

    /** The player's allowance at the terminal, rolled over to {@code today}. */
    CouncilRules.Ledger of(long terminal, UUID player, long today) {
        prune(today);
        CouncilRules.Ledger ledger = ledgers.computeIfAbsent(new Key(terminal, player), key -> new CouncilRules.Ledger());
        ledger.roll(today);
        return ledger;
    }

    private void prune(long today) {
        if (today != prunedOn) {
            ledgers.values().removeIf(ledger -> ledger.epoch != today);
            prunedOn = today;
        }
    }

    /** The allowances worth keeping: the ones that have taken something. */
    Map<Key, CouncilRules.Ledger> kept() {
        Map<Key, CouncilRules.Ledger> kept = new HashMap<>();
        ledgers.forEach((key, ledger) -> {
            if (!ledger.untouched()) {
                kept.put(key, ledger);
            }
        });
        return kept;
    }

    void put(Key key, CouncilRules.Ledger ledger) {
        ledgers.put(key, ledger);
    }

    int size() {
        return ledgers.size();
    }
}
