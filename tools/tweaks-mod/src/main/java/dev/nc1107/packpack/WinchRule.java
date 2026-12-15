package dev.nc1107.packpack;

import net.minecraft.core.Direction;

/**
 * Where a cargo winch reels from and how fast, with no game objects in it so the zone is unit tested.
 * <p>
 * The winch sits against the hull facing out through it. Its zone is the box beyond the hull: from {@link #NEAR}
 * to {@link #FAR} blocks out from the winch's centre along its facing (the first block or so is the hull itself), and
 * {@link #RADIUS} either side of that line. Every {@link #PULSE_TICKS} ticks it brings in up to {@link #STACKS_PER_PULSE}
 * stacks of loose items, which is {@code STACKS_PER_PULSE * 20 / PULSE_TICKS} stacks a second at most.
 */
final class WinchRule {
    static final double NEAR = 1.5;
    static final double FAR = 10.5;
    static final double RADIUS = 3.5;
    static final int PULSE_TICKS = 10;
    static final int STACKS_PER_PULSE = 4;
    /** Item entities with this pickup delay are held for good by whatever made them, and are left alone. */
    static final int NEVER_PICKED_UP = 32767;

    private WinchRule() {
    }

    static boolean due(long gameTime, long salt) {
        return Math.floorMod(gameTime + salt, PULSE_TICKS) == 0;
    }

    /** Whether a point at this offset from the winch's centre, in the winch's own axes, is in its zone. */
    static boolean inZone(Direction facing, double dx, double dy, double dz) {
        double along = dx * facing.getStepX() + dy * facing.getStepY() + dz * facing.getStepZ();
        if (along < NEAR || along > FAR) {
            return false;
        }
        double sideX = facing.getAxis() == Direction.Axis.X ? 0 : Math.abs(dx);
        double sideY = facing.getAxis() == Direction.Axis.Y ? 0 : Math.abs(dy);
        double sideZ = facing.getAxis() == Direction.Axis.Z ? 0 : Math.abs(dz);
        return sideX <= RADIUS && sideY <= RADIUS && sideZ <= RADIUS;
    }

    /** The stacks a winch may bring in per second at most. */
    static double stacksPerSecond() {
        return STACKS_PER_PULSE * 20.0 / PULSE_TICKS;
    }
}
