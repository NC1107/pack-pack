package dev.nc1107.packpack.mixin;

import dev.nc1107.packpack.DomeBerth;
import dev.nc1107.packpack.DomeCityFeature;
import net.minecraft.core.BlockPos;
import net.minecraft.core.registries.Registries;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.server.level.WorldGenRegion;
import net.minecraft.tags.TagKey;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.state.BlockState;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Unique;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfoReturnable;

/**
 * Features decorate a chunk after Lost Cities has built its domes and tubes, and some replace whatever stands on the
 * sea floor without asking: Hybrid Aquatic's mounds swapped the floor of a glass tube for dead coral, which a pickaxe
 * breaks, and opened a way into the domes past the airlock. Blocks tagged {@code packpack_tweaks:feature_proof} keep
 * their place while a chunk generates, and so do the first dome's city's cells ({@link DomeCityFeature#guards}) and
 * the water every dome's start sub berths in ({@link DomeBerth#guards}).
 */
@Mixin(WorldGenRegion.class)
public abstract class WorldGenRegionMixin {
    @Unique
    private static final TagKey<Block> PACKPACK$FEATURE_PROOF =
            TagKey.create(Registries.BLOCK, ResourceLocation.fromNamespaceAndPath("packpack_tweaks", "feature_proof"));

    @Inject(method = "setBlock(Lnet/minecraft/core/BlockPos;Lnet/minecraft/world/level/block/state/BlockState;II)Z",
            at = @At("HEAD"), cancellable = true)
    private void packpack$keepFeatureProof(BlockPos pos, BlockState state, int flags, int recursionLeft,
                                           CallbackInfoReturnable<Boolean> cir) {
        WorldGenRegion region = (WorldGenRegion) (Object) this;
        BlockState current = region.getBlockState(pos);
        if (current.is(PACKPACK$FEATURE_PROOF) || DomeCityFeature.guards(region.getLevel(), pos)
                || DomeBerth.guards(region.getLevel(), pos, current)) {
            cir.setReturnValue(false);
        }
    }
}
