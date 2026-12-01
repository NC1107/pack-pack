package dev.nc1107.packpack;

import dev.ryanhcode.sable.Sable;
import dev.ryanhcode.sable.companion.math.BoundingBox3ic;
import dev.ryanhcode.sable.sublevel.ServerSubLevel;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.level.block.entity.BlockEntity;
import net.minecraft.world.level.chunk.LevelChunk;

import java.util.ArrayList;
import java.util.List;

/** Finds the block entities of a ship by their block, from the chunks of its plot. */
final class ShipParts {
    private ShipParts() {
    }

    static List<BlockEntity> all(ServerLevel level, ServerSubLevel ship) {
        BoundingBox3ic b = ship.getPlot().getBoundingBox();
        List<BlockEntity> found = new ArrayList<>();
        for (int cx = b.minX() >> 4; cx <= b.maxX() >> 4; cx++) {
            for (int cz = b.minZ() >> 4; cz <= b.maxZ() >> 4; cz++) {
                LevelChunk chunk = level.getChunkSource().getChunkNow(cx, cz);
                if (chunk != null) {
                    found.addAll(chunk.getBlockEntities().values());
                }
            }
        }
        return found;
    }

    static List<BlockEntity> withBlock(ServerLevel level, ServerSubLevel ship, ResourceLocation block) {
        List<BlockEntity> found = new ArrayList<>();
        for (BlockEntity be : all(level, ship)) {
            if (BuiltInRegistries.BLOCK.getKey(be.getBlockState().getBlock()).equals(block)) {
                found.add(be);
            }
        }
        return found;
    }

    static BlockEntity first(ServerLevel level, ServerSubLevel ship, ResourceLocation block) {
        List<BlockEntity> found = withBlock(level, ship, block);
        return found.isEmpty() ? null : found.get(0);
    }

    /** The ship whose plot holds a block entity, or null for one in the world. */
    static ServerSubLevel shipOf(BlockEntity be) {
        return be.getLevel() != null && Sable.HELPER.getContaining(be) instanceof ServerSubLevel ship ? ship : null;
    }
}
