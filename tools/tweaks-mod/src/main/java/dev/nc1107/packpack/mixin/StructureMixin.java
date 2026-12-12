package dev.nc1107.packpack.mixin;

import java.util.function.Predicate;
import dev.nc1107.packpack.DomeClearance;
import dev.nc1107.packpack.OuterSea;
import dev.nc1107.packpack.VentLayout;
import net.minecraft.core.Holder;
import net.minecraft.core.RegistryAccess;
import net.minecraft.world.level.ChunkPos;
import net.minecraft.world.level.LevelHeightAccessor;
import net.minecraft.world.level.biome.Biome;
import net.minecraft.world.level.biome.BiomeSource;
import net.minecraft.world.level.chunk.ChunkGenerator;
import net.minecraft.world.level.levelgen.RandomState;
import net.minecraft.world.level.levelgen.structure.Structure;
import net.minecraft.world.level.levelgen.structure.StructureStart;
import net.minecraft.world.level.levelgen.structure.templatesystem.StructureTemplateManager;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfoReturnable;

/**
 * Under the Lost Worlds sea, a structure may not start next to a dome (see {@link DomeClearance}) or a vent field (see {@link VentLayout#CLEARANCE}): it
 * would cut through the glass and leave its hull, walls and chests inside. Every structure of every
 * mod is made by this method, so one refusal here covers them all; the structure's start comes back
 * invalid, as when it finds no valid place.
 */
@Mixin(Structure.class)
public abstract class StructureMixin {

    @Inject(method = "generate", at = @At("HEAD"), cancellable = true)
    private void packpack$keepDomesClear(RegistryAccess registries, ChunkGenerator generator, BiomeSource biomes,
                                         RandomState random, StructureTemplateManager templates, long seed,
                                         ChunkPos chunk, int references, LevelHeightAccessor level,
                                         Predicate<Holder<Biome>> validBiome, CallbackInfoReturnable<StructureStart> cir) {
        if (OuterSea.has(generator) && (DomeClearance.reaches(chunk) || VentLayout.crowds(chunk.getMiddleBlockX(), chunk.getMiddleBlockZ()))) {
            cir.setReturnValue(StructureStart.INVALID_START);
        }
    }
}
