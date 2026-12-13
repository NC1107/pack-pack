package dev.nc1107.packpack;

/**
 * Vanilla's underwater specks (SuspendedParticle) are spawned all through any water, about 1400 a second around the
 * player, and a kelp forest shows them as thick drifting dust against the plants. Near seaweed only this share of them
 * is kept; open water and every other particle are left alone, and the particle setting is the player's.
 */
public final class SeaweedParticles {
    static final double KEEP = 0.3;

    private SeaweedParticles() {
    }

    /** Whether a speck is spawned: always in open water, and by the share KEEP when seaweed is next to it. */
    public static boolean keeps(boolean nextToSeaweed, double roll) {
        return !nextToSeaweed || roll < KEEP;
    }
}
