package dev.nc1107.packpack;

/**
 * When a camera in air under the sea sees the sea as the sea, and in what colour.
 *
 * <p>A player swimming at the sea floor sees Clear Water's underwater fog: the biome's water fog colour, brightened by
 * vanilla's water vision and the same at noon and at midnight, since no daylight reaches 200 m. A player in the start
 * sub's cabin or a dome is in air, so the client used the air fog and drew the sky behind everything seen through the
 * glass: dark blue at night with the stars in it, which made the lit cabin darker than the sea outside it. Under the
 * sea, a camera in air gets the water's fog instead (UnderSeaFog).
 *
 * <p>Under the sea, in air or swimming, there are no clouds, stars, sun or moon; the sky is the light coming down
 * through the water instead (UnderSeaSkyMixin, UnderSeaSky): the fog colour at the horizon, lighter overhead. Both
 * follow the day, so looking up from the sea floor still tells noon from midnight, and near the surface both take the
 * green cast of the poisoned sky (ToxicTint).
 */
public final class UnderSeaView {

    /** How far under the water's surface the camera has to be: a boat or a raft at the surface keeps its sky. */
    public static final int MIN_DEPTH_BLOCKS = 4;
    /** Vanilla's underwater fog starts behind the camera. */
    public static final float FOG_NEAR = -8.0f;
    /** pack/config/clearwater.jsonc fogFarPlaneWater, which tests/test_under_sea_view.py holds this to. */
    public static final float FOG_FAR = 150.0f;
    /** How bright the sea is at midnight against noon. */
    public static final float NIGHT_BRIGHTNESS = 0.3f;
    /** How far down the toxic sky's green cast reaches, fading to nothing at this depth. */
    public static final double SURFACE_CAST_DEPTH = 48.0;
    /** How much of the toxic light's hue the water right under the surface takes at full toxicity. */
    public static final float SURFACE_CAST = 0.45f;
    /** How much of the light from above shows straight overhead. */
    public static final float ZENITH_GLOW = 0.5f;
    /** The light coming down through clean water, and through water under a toxic sky. */
    static final float[] CLEAN_LIGHT = {0.55f, 0.85f, 1.0f};
    static final float[] TOXIC_LIGHT = {0.62f, 0.82f, 0.34f};

    private UnderSeaView() {
    }

    /**
     * @param cameraInFluid whether the camera is in a fluid (then vanilla's own fog applies)
     * @param overworld whether the camera is in the overworld, the only dimension with this sea
     * @param surfaceIsWater whether the highest motion-blocking block over the camera's column is water
     * @param cameraY the camera's height
     * @param surfaceY the height of that column's heightmap, one above its highest motion-blocking block
     */
    public static boolean applies(boolean cameraInFluid, boolean overworld, boolean surfaceIsWater, double cameraY,
                                  int surfaceY) {
        return !cameraInFluid && underTheSea(overworld, surfaceIsWater, cameraY, surfaceY);
    }

    /** Whether the camera is under the sea, in air or in the water: no clouds and no sky, only the light from above. */
    public static boolean underTheSea(boolean overworld, boolean surfaceIsWater, double cameraY, int surfaceY) {
        return overworld && surfaceIsWater && cameraY <= surfaceY - MIN_DEPTH_BLOCKS;
    }

    /** How much daylight the sky has, 1 from morning to evening and 0 at night, as vanilla's sky colour fades. */
    public static float daylight(float timeOfDay) {
        return ToxicTint.clamp((float) Math.cos(timeOfDay * Math.PI * 2.0) * 2.0f + 0.5f);
    }

    /** The sea's fog colour at a time of day, with the toxic sky's green cast near the surface. */
    public static float[] seaColour(float[] fog, float daylight, float toxicity, double depth) {
        double nearSurface = Math.max(0.0, 1.0 - depth / SURFACE_CAST_DEPTH);
        float[] cast = ToxicTint.towardsHue(fog, TOXIC_LIGHT, SURFACE_CAST * ToxicTint.clamp(toxicity) * (float) nearSurface);
        return scaled(cast, brightness(daylight));
    }

    /** The colour straight overhead: the sea's colour lit by what comes down through the water. */
    public static float[] zenithColour(float[] sea, float daylight, float toxicity) {
        float t = ToxicTint.clamp(toxicity);
        float[] light = new float[3];
        for (int i = 0; i < 3; i++) {
            light[i] = ToxicTint.lerp(CLEAN_LIGHT[i], TOXIC_LIGHT[i], t) * brightness(daylight);
        }
        float[] out = new float[3];
        for (int i = 0; i < 3; i++) {
            out[i] = ToxicTint.lerp(sea[i], light[i], ZENITH_GLOW);
        }
        return out;
    }

    private static float brightness(float daylight) {
        return ToxicTint.lerp(NIGHT_BRIGHTNESS, 1.0f, ToxicTint.clamp(daylight));
    }

    private static float[] scaled(float[] colour, float by) {
        return new float[]{colour[0] * by, colour[1] * by, colour[2] * by};
    }

    /** The water fog colour as vanilla shows it to a player whose eyes have got used to the water: full water vision. */
    public static float[] adaptedColour(int rgb) {
        float red = (rgb >> 16 & 0xFF) / 255.0f;
        float green = (rgb >> 8 & 0xFF) / 255.0f;
        float blue = (rgb & 0xFF) / 255.0f;
        if (red == 0.0f || green == 0.0f || blue == 0.0f) {
            return new float[]{red, green, blue};
        }
        float scale = Math.min(1.0f / red, Math.min(1.0f / green, 1.0f / blue));
        return new float[]{red * scale, green * scale, blue * scale};
    }
}
