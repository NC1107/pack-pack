package dev.nc1107.packpack;

import com.mojang.blaze3d.vertex.PoseStack;
import com.mojang.blaze3d.vertex.VertexConsumer;
import com.mojang.math.Axis;
import net.minecraft.client.Minecraft;
import net.minecraft.client.renderer.MultiBufferSource;
import net.minecraft.client.renderer.RenderType;
import net.minecraft.client.renderer.entity.EntityRenderer;
import net.minecraft.client.renderer.entity.EntityRendererProvider;
import net.minecraft.client.renderer.texture.OverlayTexture;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.util.Mth;
import net.minecraft.world.entity.HumanoidArm;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.phys.Vec3;
import net.neoforged.api.distmarker.Dist;
import net.neoforged.bus.api.SubscribeEvent;
import net.neoforged.fml.common.EventBusSubscriber;
import net.neoforged.neoforge.client.event.EntityRenderersEvent;

/** Draws the bolt and the line from the diver's gun hand to it. */
@EventBusSubscriber(modid = PackPackTweaks.MOD_ID, value = Dist.CLIENT)
public final class HarpoonClient {
    private HarpoonClient() {
    }

    @SubscribeEvent
    public static void registerRenderers(EntityRenderersEvent.RegisterRenderers event) {
        event.registerEntityRenderer(Harpoon.BOLT.get(), Renderer::new);
    }

    static final class Renderer extends EntityRenderer<HarpoonBolt> {
        private static final ResourceLocation TEXTURE =
                ResourceLocation.fromNamespaceAndPath(PackPackTweaks.MOD_ID, "textures/entity/harpoon_bolt.png");
        private static final float HALF_LENGTH = 0.5f;
        private static final float HALF_WIDTH = 0.1f;
        private static final int LINE_SEGMENTS = 16;

        Renderer(EntityRendererProvider.Context context) {
            super(context);
        }

        @Override
        public ResourceLocation getTextureLocation(HarpoonBolt bolt) {
            return TEXTURE;
        }

        @Override
        public void render(HarpoonBolt bolt, float yaw, float partialTick, PoseStack stack, MultiBufferSource buffers, int light) {
            drawBolt(bolt, partialTick, stack, buffers, light);
            if (bolt.getOwner() instanceof Player owner) {
                drawLine(bolt, owner, partialTick, stack, buffers);
            }
            super.render(bolt, yaw, partialTick, stack, buffers, light);
        }

        private void drawBolt(HarpoonBolt bolt, float partialTick, PoseStack stack, MultiBufferSource buffers, int light) {
            stack.pushPose();
            stack.mulPose(Axis.YP.rotationDegrees(Mth.lerp(partialTick, bolt.yRotO, bolt.getYRot()) - 90.0f));
            stack.mulPose(Axis.ZP.rotationDegrees(Mth.lerp(partialTick, bolt.xRotO, bolt.getXRot())));
            VertexConsumer consumer = buffers.getBuffer(RenderType.entityCutoutNoCull(TEXTURE));
            PoseStack.Pose pose = stack.last();
            blade(consumer, pose, light, 0, HALF_WIDTH);
            blade(consumer, pose, light, HALF_WIDTH, 0);
            stack.popPose();
        }

        /** One flat quad along the bolt, `up` high and `side` wide, so two of them cross like an arrow's fins. */
        private static void blade(VertexConsumer consumer, PoseStack.Pose pose, int light, float up, float side) {
            vertex(consumer, pose, light, -HALF_LENGTH, -up, -side, 0, 0);
            vertex(consumer, pose, light, HALF_LENGTH, -up, -side, 1, 0);
            vertex(consumer, pose, light, HALF_LENGTH, up, side, 1, 1);
            vertex(consumer, pose, light, -HALF_LENGTH, up, side, 0, 1);
        }

        private static void vertex(VertexConsumer consumer, PoseStack.Pose pose, int light, float x, float y, float z, float u, float v) {
            consumer.addVertex(pose, x, y, z).setColor(255, 255, 255, 255).setUv(u, v)
                    .setOverlay(OverlayTexture.NO_OVERLAY).setLight(light).setNormal(pose, 0.0f, 1.0f, 0.0f);
        }

        private void drawLine(HarpoonBolt bolt, Player owner, float partialTick, PoseStack stack, MultiBufferSource buffers) {
            Vec3 hand = gunHand(owner, partialTick);
            double boltX = Mth.lerp(partialTick, bolt.xo, bolt.getX());
            double boltY = Mth.lerp(partialTick, bolt.yo, bolt.getY());
            double boltZ = Mth.lerp(partialTick, bolt.zo, bolt.getZ());
            Vec3 along = hand.subtract(boltX, boltY, boltZ);
            VertexConsumer consumer = buffers.getBuffer(RenderType.lineStrip());
            PoseStack.Pose pose = stack.last();
            Vec3 direction = along.normalize();
            for (int segment = 0; segment <= LINE_SEGMENTS; segment++) {
                float fraction = (float) segment / LINE_SEGMENTS;
                consumer.addVertex(pose, (float) (along.x * fraction), (float) (along.y * fraction), (float) (along.z * fraction))
                        .setColor(60, 40, 30, 255).setNormal(pose, (float) direction.x, (float) direction.y, (float) direction.z);
            }
        }

        /** Where the line leaves the diver: the muzzle in first person, the held gun in the third. */
        private Vec3 gunHand(Player owner, float partialTick) {
            int side = owner.getMainArm() == HumanoidArm.RIGHT ? 1 : -1;
            if (!owner.getMainHandItem().is(Harpoon.GUN.get())) {
                side = -side;
            }
            double x = Mth.lerp(partialTick, owner.xo, owner.getX());
            double y = Mth.lerp(partialTick, owner.yo, owner.getY());
            double z = Mth.lerp(partialTick, owner.zo, owner.getZ());
            boolean firstPerson = owner == Minecraft.getInstance().player && Minecraft.getInstance().options.getCameraType().isFirstPerson();
            if (firstPerson) {
                Vec3 look = owner.getViewVector(partialTick);
                Vec3 right = look.cross(new Vec3(0, 1, 0)).normalize().scale(-0.25 * side);
                return new Vec3(x, y + owner.getEyeHeight(), z).add(look.scale(0.7)).add(right).subtract(0, 0.3, 0);
            }
            float body = Mth.lerp(partialTick, owner.yBodyRotO, owner.yBodyRot) * Mth.DEG_TO_RAD;
            double sin = Mth.sin(body);
            double cos = Mth.cos(body);
            return new Vec3(x - cos * side * 0.35 - sin * 0.6, y + owner.getEyeHeight() - 0.5, z - sin * side * 0.35 + cos * 0.6);
        }
    }
}
