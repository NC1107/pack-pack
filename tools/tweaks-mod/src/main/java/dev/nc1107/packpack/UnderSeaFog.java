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

/** The underwater fog for a camera in air under the sea (see UnderSeaView for why). */
@EventBusSubscriber(modid = PackPackTweaks.MOD_ID, value = Dist.CLIENT)
public final class UnderSeaFog {

    private UnderSeaFog() {
    }

    public static boolean active(Camera camera) {
        ClientLevel level = Minecraft.getInstance().level;
        if (level == null || !camera.isInitialized()) {
            return false;
        }
        BlockPos at = BlockPos.containing(camera.getPosition());
        int surface = level.getHeight(Heightmap.Types.MOTION_BLOCKING, at.getX(), at.getZ());
        boolean surfaceIsWater = level.getFluidState(new BlockPos(at.getX(), surface - 1, at.getZ())).is(FluidTags.WATER);
        return UnderSeaView.applies(camera.getFluidInCamera() != FogType.NONE, level.dimension() == Level.OVERWORLD,
            surfaceIsWater, camera.getPosition().y, surface);
    }

    @SubscribeEvent
    public static void colour(ViewportEvent.ComputeFogColor event) {
        if (!active(event.getCamera())) {
            return;
        }
        ClientLevel level = Minecraft.getInstance().level;
        int water = level.getBiome(BlockPos.containing(event.getCamera().getPosition())).value().getWaterFogColor();
        float[] colour = UnderSeaView.adaptedColour(water);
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
