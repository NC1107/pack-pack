package dev.nc1107.packpack;

/** When the relic thruster runs, as plain logic: the block entity feeds it what it sees, and JUnit holds it to the rule. */
final class ThrusterRule {
    /** How far from the thruster a repaired relic battery still runs it. */
    static final int BATTERY_REACH = 16;

    private ThrusterRule() {
    }

    /** The thruster generates on a redstone signal, or while a repaired and powered battery is in reach. */
    static boolean runs(boolean signal, boolean batteryRuns) {
        return signal || batteryRuns;
    }

    /** Whether a battery of this state, this far away (squared), is one that runs the thruster. */
    static boolean batteryPowers(boolean repaired, boolean powered, double distanceSqr) {
        return repaired && powered && distanceSqr <= (double) BATTERY_REACH * BATTERY_REACH;
    }

    /** The block state is brought in line on the first check after a load, and afterwards only when the battery's say changed. */
    static boolean needsRefresh(boolean reconciled, boolean batteryWas, boolean batteryIs) {
        return !reconciled || batteryWas != batteryIs;
    }
}
