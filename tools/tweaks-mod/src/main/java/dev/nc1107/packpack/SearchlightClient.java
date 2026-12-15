package dev.nc1107.packpack;

import net.minecraft.client.renderer.entity.NoopRenderer;
import net.neoforged.api.distmarker.Dist;
import net.neoforged.bus.api.SubscribeEvent;
import net.neoforged.fml.common.EventBusSubscriber;
import net.neoforged.neoforge.client.event.EntityRenderersEvent;

/** The beam of a hull searchlight is only a light source, so nothing is drawn for it. */
@EventBusSubscriber(modid = PackPackTweaks.MOD_ID, value = Dist.CLIENT)
public final class SearchlightClient {
    private SearchlightClient() {
    }

    @SubscribeEvent
    public static void registerRenderers(EntityRenderersEvent.RegisterRenderers event) {
        event.registerEntityRenderer(HullSearchlight.BEAM.get(), NoopRenderer::new);
    }
}
