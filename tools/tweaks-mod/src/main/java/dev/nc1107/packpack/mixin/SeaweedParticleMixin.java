package dev.nc1107.packpack.mixin;

import dev.nc1107.packpack.SeaweedParticles;
import java.util.concurrent.ThreadLocalRandom;
import net.minecraft.client.multiplayer.ClientLevel;
import net.minecraft.client.particle.Particle;
import net.minecraft.client.particle.ParticleEngine;
import net.minecraft.core.BlockPos;
import net.minecraft.core.particles.ParticleOptions;
import net.minecraft.core.particles.ParticleTypes;
import net.minecraft.world.level.block.GrowingPlantBlock;
import net.minecraft.world.level.block.SeagrassBlock;
import net.minecraft.world.level.block.TallSeagrassBlock;
import net.minecraft.world.level.block.state.BlockState;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Shadow;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfoReturnable;

/** Thins the underwater specks that appear next to kelp and seagrass, see {@link SeaweedParticles}. */
@Mixin(ParticleEngine.class)
public abstract class SeaweedParticleMixin {
    @Shadow
    private ClientLevel level;

    @Inject(method = "createParticle", at = @At("HEAD"), cancellable = true)
    private void packpack$thinSpecksByKelp(ParticleOptions options, double x, double y, double z, double xSpeed, double ySpeed,
            double zSpeed, CallbackInfoReturnable<Particle> cir) {
        if (options.getType() != ParticleTypes.UNDERWATER || level == null) {
            return;
        }
        if (!SeaweedParticles.keeps(seaweedAround(BlockPos.containing(x, y, z)), ThreadLocalRandom.current().nextDouble())) {
            cir.setReturnValue(null);
        }
    }

    private boolean seaweedAround(BlockPos center) {
        for (BlockPos cell : BlockPos.betweenClosed(center.offset(-1, -1, -1), center.offset(1, 1, 1))) {
            BlockState state = level.getBlockState(cell);
            if (state.getBlock() instanceof GrowingPlantBlock || state.getBlock() instanceof SeagrassBlock
                    || state.getBlock() instanceof TallSeagrassBlock) {
                return true;
            }
        }
        return false;
    }
}
