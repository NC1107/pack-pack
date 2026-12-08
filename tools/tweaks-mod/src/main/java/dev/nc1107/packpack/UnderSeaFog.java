package dev.nc1107.packpack;

import net.minecraft.client.Camera;
import net.minecraft.client.Minecraft;
import net.minecraft.client.multiplayer.ClientLevel;
import net.minecraft.client.renderer.FogRenderer;
import net.minecraft.core.BlockPos;
import net.minecraft.tags.FluidTags;
import net.minecraft.world.level.Level;
import net.minecraft.world.level.levelgen.Heightmap;
import net.minecraft.world.level.material.FogType;
import net.neoforged.api.distmarker.Dist;
import net.neoforged.bus.api.SubscribeEvent;
import net.neoforged.fml.common.EventBusSubscriber;
import net.neoforged.neoforge.client.event.ViewportEvent;

/** The sea's fog for a camera under it, and the toxic sky's fog above it (see UnderSeaView and ToxicTint). */
@EventBusSubscriber(modid = PackPackTweaks.MOD_ID, value = Dist.CLIENT)
public final class UnderSeaFog {

    private static float[] seaColour = {0.0f, 0.0f, 0.0f};

    private UnderSeaFog() {
    }

    /** Whether the camera is in air under the sea, where it gets the water's fog. */
    public static boolean active(Camera camera) {
        return underTheSea(camera) && camera.getFluidInCamera() == FogType.NONE;
    }

    /** Whether the camera is under the sea, in air or swimming: no clouds, no sky, only the light from above. */
    public static boolean underTheSea(Camera camera) {
        return depth(camera) >= UnderSeaView.MIN_DEPTH_BLOCKS;
    }

    /** How far the camera is under the sea's surface, or below zero where it is not under the sea. */
    private static double depth(Camera camera) {
        ClientLevel level = Minecraft.getInstance().level;
        if (level == null || !camera.isInitialized()) {
            return -1.0;
        }
        BlockPos at = BlockPos.containing(camera.getPosition());
        int surface = level.getHeight(Heightmap.Types.MOTION_BLOCKING, at.getX(), at.getZ());
        boolean surfaceIsWater = level.getFluidState(new BlockPos(at.getX(), surface - 1, at.getZ())).is(FluidTags.WATER);
        double y = camera.getPosition().y;
        return UnderSeaView.underTheSea(level.dimension() == Level.OVERWORLD, surfaceIsWater, y, surface) ? surface - y : -1.0;
    }

    /** The sea's colour this frame, which UnderSeaSky fades the light from above into. */
    public static float[] seaColour() {
        return seaColour.clone();
    }

    @SubscribeEvent
    public static void colour(ViewportEvent.ComputeFogColor event) {
        ClientLevel level = Minecraft.getInstance().level;
        Camera camera = event.getCamera();
        double depth = depth(camera);
        if (depth < UnderSeaView.MIN_DEPTH_BLOCKS) {
            if (level != null && level.dimension() == Level.OVERWORLD && camera.getFluidInCamera() == FogType.NONE) {
                set(event, ToxicTint.sky(event.getRed(), event.getGreen(), event.getBlue(), Toxicity.client()));
            }
            return;
        }
        float[] fog = camera.getFluidInCamera() == FogType.NONE
            ? UnderSeaView.adaptedColour(level.getBiome(BlockPos.containing(camera.getPosition())).value().getWaterFogColor())
            : new float[]{event.getRed(), event.getGreen(), event.getBlue()};
        float daylight = UnderSeaView.daylight(level.getTimeOfDay((float) event.getPartialTick()));
        seaColour = UnderSeaView.seaColour(fog, daylight, Toxicity.client(), depth);
        set(event, seaColour);
    }

    private static void set(ViewportEvent.ComputeFogColor event, float[] colour) {
        event.setRed(colour[0]);
        event.setGreen(colour[1]);
        event.setBlue(colour[2]);
    }

    @SubscribeEvent
    public static void distance(ViewportEvent.RenderFog event) {
        if (!active(event.getCamera())) {
            return;
        }
        if (event.getMode() == FogRenderer.FogMode.FOG_SKY) {
            event.setNearPlaneDistance(0.0f);
            event.setFarPlaneDistance(0.0f);
        } else {
            event.setNearPlaneDistance(UnderSeaView.FOG_NEAR);
            event.setFarPlaneDistance(Math.min(event.getFarPlaneDistance(), UnderSeaView.FOG_FAR));
        }
        event.setCanceled(true);
    }
}
