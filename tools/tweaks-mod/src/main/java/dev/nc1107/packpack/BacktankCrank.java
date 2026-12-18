package dev.nc1107.packpack;

/**
 * The numbers behind filling a placed backtank by hand. Create's timer counts its wait down to zero and gives a point
 * of air on the tick after, so the wait the mixin allows is one tick shorter than the period between points.
 */
public final class BacktankCrank {

    public static final int LONGEST_WAIT_TICKS = WorldLayers.BACKTANK_FILL_PERIOD_TICKS - 1;
    public static final double HUNGER_MULTIPLIER = WorldLayers.CRANK_HUNGER_PER_MILLE / 1000.0;

    /** Create's rotation speed of a hand crank, which scales the exhaustion of each use. */
    static final float CRANK_RPM = 32;
    /** Holding the use button repeats it every four ticks. */
    static final int TICKS_PER_USE = 4;
    /** Vanilla food exhaustion that costs one hunger point. */
    static final float EXHAUSTION_PER_HUNGER_POINT = 4;

    private BacktankCrank() {
    }

    static int ticksToFill(int air, int periodTicks) {
        return air * periodTicks;
    }

    static double exhaustionToFill(int air, int periodTicks, double hungerMultiplier) {
        double uses = (double) ticksToFill(air, periodTicks) / TICKS_PER_USE;
        return uses * CRANK_RPM * hungerMultiplier;
    }
}
