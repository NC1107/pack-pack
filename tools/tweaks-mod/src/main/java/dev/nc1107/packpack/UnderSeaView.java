package dev.nc1107.packpack;

/**
 * When a camera in air under the sea sees the sea as the sea, and in what colour.
 *
 * <p>A player swimming at the sea floor sees Clear Water's underwater fog: the biome's water fog colour, brightened by
 * vanilla's water vision and the same at noon and at midnight, since no daylight reaches 200 m. A player in the start
 * sub's cabin or a dome is in air, so the client used the air fog and drew the sky behind everything seen through the
 * glass: dark blue at night with the stars in it, which made the lit cabin darker than the sea outside it. Under the
 * sea, a camera in air gets the water's fog instead (UnderSeaFog), and no sky (UnderSeaSkyMixin).
 */
public final class UnderSeaView {

    /** How far under the water's surface the camera has to be: a boat or a raft at the surface keeps its sky. */
    public static final int MIN_DEPTH_BLOCKS = 4;
    /** Vanilla's underwater fog starts behind the camera. */
    public static final float FOG_NEAR = -8.0f;
    /** pack/config/clearwater.jsonc fogFarPlaneWater, which tests/test_under_sea_view.py holds this to. */
    public static final float FOG_FAR = 150.0f;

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
        return !cameraInFluid && overworld && surfaceIsWater && cameraY <= surfaceY - MIN_DEPTH_BLOCKS;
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
