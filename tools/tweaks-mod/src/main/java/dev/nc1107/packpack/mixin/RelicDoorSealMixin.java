package dev.nc1107.packpack.mixin;

import dev.nc1107.packpack.RelicBlocks;
import net.minecraft.core.BlockPos;
import net.minecraft.world.level.BlockGetter;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.phys.shapes.Shapes;
import net.minecraft.world.phys.shapes.VoxelShape;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Pseudo;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Redirect;

/**
 * The relic door is a pressure door: Deep Seas' seal counts it as a whole block of hull whether it is open or shut.
 * The start sub has no lock, only this door into the cabin, and Deep Seas floods the compartment an open door joins to
 * the sea and lets the water's weight crush what is in it, so a diver stepping out at depth would wreck the cabin
 * behind them. Deep Seas measures a block's seal from its collision shape, which for an open door is a thin panel.
 */
@Pseudo
@Mixin(targets = "com.maxenonyme.createsubmarine.submarine.compartment.HullSeal", remap = false)
public abstract class RelicDoorSealMixin {

    @Redirect(method = "measure", at = @At(value = "INVOKE", target = "Lnet/minecraft/world/level/block/state/BlockState;"
            + "getCollisionShape(Lnet/minecraft/world/level/BlockGetter;Lnet/minecraft/core/BlockPos;)Lnet/minecraft/world/phys/shapes/VoxelShape;"),
            require = 1)
    private static VoxelShape packpack$relicDoorHolds(BlockState state, BlockGetter level, BlockPos pos) {
        return state.is(RelicBlocks.RELIC_DOOR.get()) ? Shapes.block() : state.getCollisionShape(level, pos);
    }
}
