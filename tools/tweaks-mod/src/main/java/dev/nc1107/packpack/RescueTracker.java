package dev.nc1107.packpack;

import dev.nc1107.packpack.RescueRules.Admission;
import dev.nc1107.packpack.RescueRules.Reading;
import dev.nc1107.packpack.RescueRules.Step;
import dev.nc1107.packpack.RescueRules.Trigger;

import java.util.EnumSet;
import java.util.List;
import java.util.Set;

/**
 * What the rescue remembers about one player between ticks, as pure decisions: which triggers are active, when the
 * last rescue was, and how many of the cap they have used.
 * <p>
 * A rescue that only warns (the player is already in a sealed cell, so there is nowhere better to put them) is given on
 * the rising edge of a trigger and costs nothing. A rescue that refills air or moves the player is retried every
 * cooldown while the trigger lasts and counts toward the cap once it has really done one of the two, which the caller
 * reports to {@link #settle}. A rescue that found no anchor to go to counts for nothing but still waits out the cooldown,
 * so it cannot write a line every tick.
 */
final class RescueTracker {
    static final long NEVER = Long.MIN_VALUE / 4;

    /** What to do on this tick: the steps to run, in order, and whether the cap was reached for the first time. */
    record Decision(Set<Trigger> rose, Set<Trigger> active, List<Step> steps, boolean newlyCapped) {
    }

    private Set<Trigger> active = EnumSet.noneOf(Trigger.class);
    private long lastRescue = NEVER;
    private int rescues;
    private boolean capLogged;

    Set<Trigger> active() {
        return active;
    }

    int rescues() {
        return rescues;
    }

    /** Decides this tick. In {@code observe_only} (not {@code act}) triggers are tracked and nothing is ever to be done. */
    Decision decide(long now, Reading reading, boolean act) {
        Set<Trigger> before = active;
        active = RescueRules.evaluate(reading, before);
        Set<Trigger> rose = RescueRules.rising(active, before);
        if (!act || active.isEmpty()) {
            return new Decision(rose, active, List.of(), false);
        }
        List<Step> ladder = RescueRules.ladder(active, reading.sealed());
        if (ladder.size() == 1) {
            return new Decision(rose, active, rose.isEmpty() ? List.of() : ladder, false);
        }
        Admission admission = RescueRules.admit(now, lastRescue, rescues);
        boolean newlyCapped = admission == Admission.CAPPED && !capLogged;
        capLogged |= newlyCapped;
        if (admission != Admission.GO) {
            return new Decision(rose, active, List.of(), newlyCapped);
        }
        lastRescue = now;
        return new Decision(rose, active, ladder, false);
    }

    /** Reports whether the rescue just decided refilled air or moved the player, which is what counts toward the cap. */
    void settle(boolean changedSomething) {
        if (changedSomething) {
            rescues++;
        }
    }

    /** A teleport is a jump, not a movement or a descent, and what put the player in danger is behind them. */
    void startOver() {
        active = EnumSet.noneOf(Trigger.class);
    }

    void reset() {
        rescues = 0;
        lastRescue = NEVER;
        capLogged = false;
    }
}
