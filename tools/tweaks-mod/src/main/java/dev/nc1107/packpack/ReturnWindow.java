package dev.nc1107.packpack;

/**
 * When a player who logged in aboard a ship is kept with it by the server, as a pure decision (see {@link CrewReturn}).
 */
final class ReturnWindow {
    /**
     * Sable gives up waiting for the client after 160 ticks ({@code PlayerMixin.sable$tickStopFreezing}); the same time
     * is allowed here, and a client that is slower than that is on its own.
     */
    static final long MAX_AGE_TICKS = 160;

    private ReturnWindow() {
    }

    /**
     * Whether the server ties the player to the ship this tick. It only does while the window lasts, the ship the
     * player left is loaded, the player is where its hull is (a swimmer who left it is not dragged along), and the
     * server has not already got them tracked by it, which is when Sable moves them with the ship by itself.
     */
    static boolean tie(long ageTicks, boolean shipLoaded, boolean aboard, boolean alreadyTracked) {
        return ageTicks >= 0 && ageTicks <= MAX_AGE_TICKS && shipLoaded && aboard && !alreadyTracked;
    }

    /**
     * Whether Deep Seas' diver pressure is held off a returning player. Even tied to the ship, the client can put them
     * back at its stale login position for a sample or two before it has the ship (the crew tier's stale_position):
     * outside the hull, wet and not sealed, which one pressure check below the unsuited limit would make lethal. Only
     * inside the window, and only that damage.
     */
    static boolean holdsOffPressure(long ageTicks, boolean diverPressure) {
        return diverPressure && ageTicks >= 0 && ageTicks <= MAX_AGE_TICKS;
    }
}
