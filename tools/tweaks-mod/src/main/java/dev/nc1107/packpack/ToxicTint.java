package dev.nc1107.packpack;

/**
 * The colour the poisoned air gives the sky, the sunlight and the light that comes down into the sea, at a world
 * toxicity from 0 (vanilla's colours) to 1 (a hazy mustard-olive sky and yellowed sunlight).
 *
 * <p>The surface is mostly seen from under the sea, so the strongest tint is on the sky itself; the sunlight only
 * yellows, so blocks keep their colours readable.
 */
public final class ToxicTint {

    /** The hue of the poisoned sky; its brightness comes from the vanilla colour it replaces, so night stays night. */
    static final float[] SKY = {0.66f, 0.64f, 0.36f};
    /** The haze dims the sky a little against vanilla's clear one. */
    static final float SKY_BRIGHTNESS = 0.85f;
    /** How much of the sky's hue the haze takes at full toxicity. */
    static final float SKY_STRENGTH = 0.85f;
    /** What the sunlight is multiplied by at full toxicity. */
    static final float[] SUNLIGHT = {1.0f, 0.94f, 0.66f};

    private ToxicTint() {
    }

    public static float[] sky(float red, float green, float blue, float toxicity) {
        return towardsHue(new float[]{red, green, blue}, SKY, SKY_STRENGTH * clamp(toxicity), SKY_BRIGHTNESS);
    }

    public static float[] sunlight(float red, float green, float blue, float toxicity) {
        float t = clamp(toxicity);
        return new float[]{
            red * lerp(1.0f, SUNLIGHT[0], t),
            green * lerp(1.0f, SUNLIGHT[1], t),
            blue * lerp(1.0f, SUNLIGHT[2], t),
        };
    }

    /** {@code colour} moved by {@code amount} towards {@code hue} at the colour's own brightness (its brightest channel). */
    static float[] towardsHue(float[] colour, float[] hue, float amount) {
        return towardsHue(colour, hue, amount, 1.0f);
    }

    /** As above, with the hue at {@code brightness} times the colour's own. */
    static float[] towardsHue(float[] colour, float[] hue, float amount, float relativeBrightness) {
        float brightness = Math.max(colour[0], Math.max(colour[1], colour[2])) * relativeBrightness;
        float hueMax = Math.max(hue[0], Math.max(hue[1], hue[2]));
        float[] out = new float[3];
        for (int i = 0; i < 3; i++) {
            out[i] = lerp(colour[i], hue[i] / hueMax * brightness, amount);
        }
        return out;
    }

    static float lerp(float from, float to, float amount) {
        return from + (to - from) * amount;
    }

    static float clamp(float value) {
        return Math.max(0.0f, Math.min(1.0f, value));
    }
}
