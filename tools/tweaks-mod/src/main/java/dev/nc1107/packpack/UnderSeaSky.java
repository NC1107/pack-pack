package dev.nc1107.packpack;

import com.mojang.blaze3d.systems.RenderSystem;
import com.mojang.blaze3d.vertex.BufferBuilder;
import com.mojang.blaze3d.vertex.BufferUploader;
import com.mojang.blaze3d.vertex.DefaultVertexFormat;
import com.mojang.blaze3d.vertex.Tesselator;
import com.mojang.blaze3d.vertex.VertexFormat;
import net.minecraft.client.Minecraft;
import net.minecraft.client.multiplayer.ClientLevel;
import net.minecraft.client.renderer.GameRenderer;
import org.joml.Matrix4f;

/**
 * What a camera under the sea sees in place of the sky: a dome that is the sea's fog colour at the horizon and the
 * light coming down through the water overhead (see UnderSeaView), drawn behind everything as vanilla's sky is.
 */
public final class UnderSeaSky {

    private static final float RADIUS = 100.0f;
    private static final int RINGS = 8;
    private static final int SEGMENTS = 16;

    private UnderSeaSky() {
    }

    public static void render(Matrix4f frustum, float partialTick) {
        ClientLevel level = Minecraft.getInstance().level;
        if (level == null) {
            return;
        }
        float[] horizon = UnderSeaFog.seaColour();
        float daylight = UnderSeaView.daylight(level.getTimeOfDay(partialTick));
        float[] zenith = UnderSeaView.zenithColour(horizon, daylight, Toxicity.client());

        BufferBuilder buffer = Tesselator.getInstance().begin(VertexFormat.Mode.QUADS, DefaultVertexFormat.POSITION_COLOR);
        for (int ring = 0; ring < RINGS; ring++) {
            double low = Math.PI / 2.0 * ring / RINGS;
            double high = Math.PI / 2.0 * (ring + 1) / RINGS;
            float[] lowColour = colourAt(horizon, zenith, low);
            float[] highColour = colourAt(horizon, zenith, high);
            for (int segment = 0; segment < SEGMENTS; segment++) {
                double from = Math.PI * 2.0 * segment / SEGMENTS;
                double to = Math.PI * 2.0 * (segment + 1) / SEGMENTS;
                vertex(buffer, frustum, low, from, lowColour);
                vertex(buffer, frustum, high, from, highColour);
                vertex(buffer, frustum, high, to, highColour);
                vertex(buffer, frustum, low, to, lowColour);
            }
        }
        RenderSystem.depthMask(false);
        RenderSystem.disableCull();
        RenderSystem.setShader(GameRenderer::getPositionColorShader);
        RenderSystem.setShaderColor(1.0f, 1.0f, 1.0f, 1.0f);
        BufferUploader.drawWithShader(buffer.buildOrThrow());
        RenderSystem.enableCull();
        RenderSystem.depthMask(true);
    }

    /** The light gathers overhead: most of the dome is close to the fog colour, the glow is in its top third. */
    private static float[] colourAt(float[] horizon, float[] zenith, double elevation) {
        float glow = (float) Math.pow(Math.sin(elevation), 3.0);
        return new float[]{
            ToxicTint.lerp(horizon[0], zenith[0], glow),
            ToxicTint.lerp(horizon[1], zenith[1], glow),
            ToxicTint.lerp(horizon[2], zenith[2], glow),
        };
    }

    private static void vertex(BufferBuilder buffer, Matrix4f frustum, double elevation, double azimuth, float[] colour) {
        float flat = (float) Math.cos(elevation) * RADIUS;
        buffer.addVertex(frustum, flat * (float) Math.cos(azimuth), (float) Math.sin(elevation) * RADIUS,
                flat * (float) Math.sin(azimuth))
            .setColor(colour[0], colour[1], colour[2], 1.0f);
    }
}
