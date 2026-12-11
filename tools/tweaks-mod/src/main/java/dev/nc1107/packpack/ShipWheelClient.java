package dev.nc1107.packpack;

import com.mojang.blaze3d.platform.InputConstants;
import com.mojang.blaze3d.vertex.PoseStack;
import com.mojang.math.Axis;
import net.minecraft.client.Minecraft;
import net.minecraft.client.gui.screens.PauseScreen;
import net.minecraft.client.renderer.MultiBufferSource;
import net.minecraft.client.renderer.RenderType;
import net.minecraft.client.renderer.blockentity.BlockEntityRenderer;
import net.minecraft.client.renderer.blockentity.BlockEntityRendererProvider;
import net.minecraft.client.renderer.texture.OverlayTexture;
import net.minecraft.client.resources.model.BakedModel;
import net.minecraft.client.resources.model.ModelResourceLocation;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.world.level.block.HorizontalDirectionalBlock;
import net.neoforged.api.distmarker.Dist;
import net.neoforged.bus.api.SubscribeEvent;
import net.neoforged.fml.common.EventBusSubscriber;
import net.neoforged.neoforge.client.event.EntityRenderersEvent;
import net.neoforged.neoforge.client.event.ClientTickEvent;
import net.neoforged.neoforge.client.event.ModelEvent;
import net.neoforged.neoforge.client.event.MovementInputUpdateEvent;
import net.neoforged.neoforge.client.event.ScreenEvent;
import net.neoforged.neoforge.network.PacketDistributor;

/**
 * The wheel on the captain's side: while the player holds it, the movement keys steer the ship instead of the player,
 * and it draws the wheel's rim, spokes and handles turned to the rudder. The pedestal under it is the block's own model.
 */
@EventBusSubscriber(modid = PackPackTweaks.MOD_ID, value = Dist.CLIENT)
public final class ShipWheelClient {
    private static final ModelResourceLocation RIM = ModelResourceLocation.standalone(
            ResourceLocation.fromNamespaceAndPath(PackPackTweaks.MOD_ID, "block/ship_wheel_rim"));
    /** Where the wheel's hub is in the block, and how far the helm console leans it back towards the captain. */
    private static final double HUB_X = 0.5, HUB_Y = 10.0 / 16, HUB_Z = 11.0 / 16;
    private static final float LEAN = 20.0f;

    private static BlockPos held;
    private static int sent;

    private ShipWheelClient() {
    }

    static void control(BlockPos pos, boolean on) {
        held = on ? pos : null;
        sent = 0;
    }

    private static int keysDown(Minecraft minecraft) {
        long window = minecraft.getWindow().getWindow();
        int mask = 0;
        for (String order : WheelKeys.ORDERS) {
            if (InputConstants.isKeyDown(window, WheelKeys.GLFW.get(order))) {
                mask |= WheelKeys.bit(order);
            }
        }
        return mask;
    }

    @SubscribeEvent
    public static void tick(ClientTickEvent.Post event) {
        if (held == null) {
            return;
        }
        Minecraft minecraft = Minecraft.getInstance();
        if (minecraft.player == null || minecraft.level == null || minecraft.screen != null) {
            letGo(minecraft);
            return;
        }
        int mask = keysDown(minecraft);
        if (mask != sent) {
            sent = mask;
            PacketDistributor.sendToServer(new ShipWheel.Keys(held, mask));
        }
    }

    private static void letGo(Minecraft minecraft) {
        if (minecraft.getConnection() != null && held != null) {
            PacketDistributor.sendToServer(new ShipWheel.Keys(held, WheelKeys.RELEASE));
        }
        held = null;
        sent = 0;
    }

    /** Esc lets go of the wheel and nothing else: the game menu would only come up over a captain who has already let go. */
    @SubscribeEvent
    public static void escape(ScreenEvent.Opening event) {
        if (held != null && event.getNewScreen() instanceof PauseScreen) {
            event.setCanceled(true);
            letGo(Minecraft.getInstance());
        }
    }

    /** At the wheel the keys are not the player's: W would walk, space jump, and shift would step off the seat. */
    @SubscribeEvent
    public static void input(MovementInputUpdateEvent event) {
        if (held == null) {
            return;
        }
        var input = event.getInput();
        input.up = input.down = input.left = input.right = false;
        input.forwardImpulse = 0;
        input.leftImpulse = 0;
        input.jumping = false;
        input.shiftKeyDown = false;
    }

    @SubscribeEvent
    public static void registerRenderers(EntityRenderersEvent.RegisterRenderers event) {
        event.registerBlockEntityRenderer(ShipWheel.BLOCK_ENTITY.get(), Renderer::new);
    }

    @SubscribeEvent
    public static void registerRim(ModelEvent.RegisterAdditional event) {
        event.register(RIM);
    }

    static final class Renderer implements BlockEntityRenderer<ShipWheelBlockEntity> {
        Renderer(BlockEntityRendererProvider.Context context) {
        }

        @Override
        public void render(ShipWheelBlockEntity wheel, float partialTick, PoseStack stack, MultiBufferSource buffers, int light, int overlay) {
            Minecraft minecraft = Minecraft.getInstance();
            BakedModel rim = minecraft.getModelManager().getModel(RIM);
            Direction facing = wheel.getBlockState().getValue(HorizontalDirectionalBlock.FACING);
            stack.pushPose();
            stack.translate(0.5, 0.0, 0.5);
            stack.mulPose(Axis.YP.rotationDegrees(-facing.toYRot()));
            stack.translate(HUB_X - 0.5, HUB_Y, HUB_Z - 0.5);
            stack.mulPose(Axis.XP.rotationDegrees(-LEAN));
            stack.mulPose(Axis.ZP.rotationDegrees((float) wheel.drawnAngle(System.nanoTime())));
            stack.translate(-0.5, -0.5, -0.5);
            minecraft.getBlockRenderer().getModelRenderer().renderModel(stack.last(), buffers.getBuffer(RenderType.cutout()),
                    wheel.getBlockState(), rim, 1.0f, 1.0f, 1.0f, light, OverlayTexture.NO_OVERLAY);
            stack.popPose();
        }
    }
}
