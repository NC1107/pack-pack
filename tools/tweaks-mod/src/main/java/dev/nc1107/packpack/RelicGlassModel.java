package dev.nc1107.packpack;

import java.util.ArrayList;
import java.util.EnumMap;
import java.util.List;
import java.util.Map;
import net.minecraft.client.renderer.RenderType;
import net.minecraft.client.renderer.block.model.BakedQuad;
import net.minecraft.client.resources.model.BakedModel;
import net.minecraft.client.resources.model.ModelResourceLocation;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.util.RandomSource;
import net.minecraft.world.level.BlockAndTintGetter;
import net.minecraft.world.level.block.state.BlockState;
import net.neoforged.api.distmarker.Dist;
import net.neoforged.bus.api.SubscribeEvent;
import net.neoforged.fml.common.EventBusSubscriber;
import net.neoforged.neoforge.client.event.ModelEvent;
import net.neoforged.neoforge.client.model.BakedModelWrapper;
import net.neoforged.neoforge.client.model.data.ModelData;
import net.neoforged.neoforge.client.model.data.ModelProperty;

/**
 * Relic glass draws its frame only along the edges of a pane, where the glass meets something else. Framed on every
 * block, a wall of it seen from the cabin was a dense dark cage, and through it the frames of the walls behind.
 */
@EventBusSubscriber(modid = PackPackTweaks.MOD_ID, value = Dist.CLIENT)
public final class RelicGlassModel {
    private static final ModelResourceLocation BLOCK =
            new ModelResourceLocation(ResourceLocation.fromNamespaceAndPath(PackPackTweaks.MOD_ID, "relic_glass"), "");
    private static final ModelResourceLocation FRAME =
            ModelResourceLocation.standalone(ResourceLocation.fromNamespaceAndPath(PackPackTweaks.MOD_ID, "block/relic_glass_frame"));
    private static final ModelProperty<Integer> GLASS_AROUND = new ModelProperty<>();
    private static final int VERTEX_STRIDE = 8;

    private RelicGlassModel() {
    }

    @SubscribeEvent
    public static void registerFrame(ModelEvent.RegisterAdditional event) {
        event.register(FRAME);
    }

    @SubscribeEvent
    public static void wrap(ModelEvent.ModifyBakingResult event) {
        Map<ModelResourceLocation, BakedModel> models = event.getModels();
        BakedModel pane = models.get(BLOCK);
        BakedModel frame = models.get(FRAME);
        if (pane != null && frame != null) {
            models.put(BLOCK, new Connected(pane, frame));
        }
    }

    /** One bit per direction, set where the neighbour is relic glass too. */
    static int glassAround(BlockAndTintGetter level, BlockPos pos, BlockState state) {
        int mask = 0;
        BlockPos.MutableBlockPos next = new BlockPos.MutableBlockPos();
        for (Direction direction : Direction.values()) {
            if (level.getBlockState(next.setWithOffset(pos, direction)).is(state.getBlock())) {
                mask |= 1 << direction.ordinal();
            }
        }
        return mask;
    }

    /** The edge of its face a frame strip runs along: the in-plane direction its centre is furthest out towards. */
    static Direction edgeOf(BakedQuad quad) {
        int[] vertices = quad.getVertices();
        float[] centre = new float[3];
        for (int vertex = 0; vertex < 4; vertex++) {
            for (int axis = 0; axis < 3; axis++) {
                centre[axis] += Float.intBitsToFloat(vertices[vertex * VERTEX_STRIDE + axis]) / 4f;
            }
        }
        Direction.Axis faceAxis = quad.getDirection().getAxis();
        Direction edge = null;
        float furthest = -1f;
        for (Direction.Axis axis : Direction.Axis.values()) {
            if (axis == faceAxis) {
                continue;
            }
            float offset = centre[axis.ordinal()] - 0.5f;
            if (Math.abs(offset) > furthest) {
                furthest = Math.abs(offset);
                edge = Direction.fromAxisAndDirection(axis, offset < 0 ? Direction.AxisDirection.NEGATIVE : Direction.AxisDirection.POSITIVE);
            }
        }
        return edge;
    }

    private record Strip(BakedQuad quad, int edgeBit) {
    }

    static final class Connected extends BakedModelWrapper<BakedModel> {
        private final Map<Direction, List<Strip>> strips = new EnumMap<>(Direction.class);

        Connected(BakedModel pane, BakedModel frame) {
            super(pane);
            RandomSource random = RandomSource.create(0L);
            for (Direction side : Direction.values()) {
                List<Strip> sideStrips = new ArrayList<>();
                for (BakedQuad quad : frame.getQuads(null, side, random)) {
                    sideStrips.add(new Strip(quad, 1 << edgeOf(quad).ordinal()));
                }
                strips.put(side, sideStrips);
            }
        }

        @Override
        public ModelData getModelData(BlockAndTintGetter level, BlockPos pos, BlockState state, ModelData data) {
            return data.derive().with(GLASS_AROUND, glassAround(level, pos, state)).build();
        }

        @Override
        public List<BakedQuad> getQuads(BlockState state, Direction side, RandomSource random, ModelData data, RenderType renderType) {
            List<BakedQuad> pane = super.getQuads(state, side, random, data, renderType);
            if (side == null) {
                return pane;
            }
            Integer around = data.get(GLASS_AROUND);
            int glass = around == null ? 0 : around;
            List<BakedQuad> quads = new ArrayList<>(pane);
            for (Strip strip : strips.get(side)) {
                if ((glass & strip.edgeBit()) == 0) {
                    quads.add(strip.quad());
                }
            }
            return quads;
        }
    }
}
