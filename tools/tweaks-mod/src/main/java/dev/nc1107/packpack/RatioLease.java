package dev.nc1107.packpack;

/**
 * The speed ratio the helm asks of the relic shaft seal, held on a lease: it stays in force for a number of the seal's
 * own ticks and then gives way to 1, so a ratio the helm no longer renews (the ship was taken apart under LIMIT, the
 * helm was broken, nothing is left to give it back) never outlives it. A reloaded seal starts with its saved ratio on a
 * fresh lease, so the screw does not flick to full speed before the helm's first active tick renews it.
 */
final class RatioLease {
    static final float FULL = 1.0f;

    private float ratio = FULL;
    private int remaining;

    /** Puts the ratio in force for the next {@code ticks} ticks. */
    void grant(float wanted, int ticks) {
        ratio = wanted;
        remaining = ticks;
    }

    /** One tick of the seal; returns the ratio in force after it. */
    float tick() {
        if (remaining > 0) {
            remaining--;
        }
        return held();
    }

    float held() {
        return remaining > 0 ? ratio : FULL;
    }
}
