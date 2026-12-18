package dev.nc1107.packpack.mixin;

import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.world.level.LevelAccessor;
import net.minecraft.world.level.block.Blocks;
import net.minecraft.world.level.block.DoublePlantBlock;
import net.minecraft.world.level.block.TallSeagrassBlock;
import net.minecraft.world.level.block.state.BlockState;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfoReturnable;

/**
 * Tall seagrass only grows in water, yet a half whose other half is gone turns to air, as any double plant does. Hybrid
 * Aquatic's coral mounds are disks laid over the sea floor's seagrass that mark the block above them for post
 * processing, so every chunk with a mound on a seagrass bed kept air pockets in the sea once it loaded. It becomes the
 * water it stood in.
 */
@Mixin(DoublePlantBlock.class)
public abstract class TallSeagrassHalfMixin {

    @Inject(method = "updateShape", at = @At("RETURN"), cancellable = true)
    private void packpack$waterNotAir(BlockState state, Direction direction, BlockState neighbour, LevelAccessor level, BlockPos pos,
                                     BlockPos neighbourPos, CallbackInfoReturnable<BlockState> cir) {
        if ((Object) this instanceof TallSeagrassBlock && cir.getReturnValue().isAir()) {
            cir.setReturnValue(Blocks.WATER.defaultBlockState());
        }
    }
}
