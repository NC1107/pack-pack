package dev.nc1107.packpack;

import com.mojang.logging.LogUtils;
import dev.ryanhcode.sable.api.sublevel.SubLevelContainer;
import dev.ryanhcode.sable.physics.chunk.VoxelNeighborhoodState;
import dev.ryanhcode.sable.util.LevelAccelerator;
import net.minecraft.core.BlockPos;
import net.minecraft.core.registries.Registries;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.level.ChunkPos;
import net.minecraft.world.level.Level;
import net.minecraft.world.level.biome.Biomes;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.chunk.EmptyLevelChunk;
import net.minecraft.world.level.chunk.LevelChunk;
import org.slf4j.Logger;

import java.util.concurrent.atomic.AtomicLong;

/**
 * Sable 2.0.6 tells its physics about every block that changes anywhere in a server level, and for each one it
 * reads the six neighbours and their neighbours, which at a chunk border lie in the next chunk. When that chunk is
 * not loaded, {@code LevelAccelerator.grabChunkFast} (and a plain {@code ServerLevel.getBlockState} beside it) fall
 * back to {@code Level.getChunk}, which loads the chunk to full status and blocks the server thread until it is
 * there. In a world that is water everywhere that is every fluid update at a chunk edge, and with worldgen running
 * on other threads the wait can be long (Sable issue 1272, minutes under C2ME).
 *
 * <p>Nothing about the block change needs the neighbour to be loaded: Sable builds a chunk's colliders from the
 * blocks that are there when a ship comes close enough to track it, and keeps the chunks around a ship loaded. So
 * while a block change is handled, a chunk that is not loaded reads as air and no chunk is loaded. The accelerator's
 * one-chunk cache is dropped afterwards when it was handed the stand-in, so that is never served once the chunk
 * exists. Nothing else changes: assembling a ship, tracking a chunk and the rest of the physics still load what
 * they need.
 *
 * <p>{@code -Dpackpack.sableNoLoad=false} turns the fix off but keeps the counters, to measure Sable as shipped.
 */
public final class SableNoLoad {
    private static final Logger LOGGER = LogUtils.getLogger();
    private static final boolean ENABLED = !"false".equals(System.getProperty("packpack.sableNoLoad"));
    /** A load this long on the server thread is worth a line in the log, with the chunk it waited for. */
    private static final long SLOW_NANOS = 20_000_000L;
    private static final int IN_BLOCK_CHANGE = 0;
    private static final int STAND_IN_HANDED_OUT = 1;

    private static final ThreadLocal<boolean[]> SCOPE = ThreadLocal.withInitial(() -> new boolean[2]);
    private static final AtomicLong SCOPES = new AtomicLong();
    private static final AtomicLong AVOIDED = new AtomicLong();
    private static final AtomicLong LOADS = new AtomicLong();
    private static final AtomicLong LOAD_NANOS = new AtomicLong();
    private static final AtomicLong MAX_LOAD_NANOS = new AtomicLong();
    private static final AtomicLong OTHER_LOADS = new AtomicLong();

    private SableNoLoad() {
    }

    /** The collider shape around one changed block's neighbour, read without loading a chunk. */
    public static VoxelNeighborhoodState neighbourhood(LevelAccelerator accelerator, BlockPos pos, LevelChunk chunk) {
        boolean[] scope = enter();
        try {
            return VoxelNeighborhoodState.getState(accelerator, pos, chunk);
        } finally {
            leave(scope, accelerator);
        }
    }

    /** The block a changed block's neighbour holds, for the collider it gets. */
    public static BlockState neighbour(LevelAccelerator accelerator, ServerLevel level, BlockPos pos) {
        if (!ENABLED) {
            int chunkX = pos.getX() >> 4;
            int chunkZ = pos.getZ() >> 4;
            boolean absent = !level.hasChunk(chunkX, chunkZ);
            long started = System.nanoTime();
            BlockState state = level.getBlockState(pos);
            if (absent) {
                recordLoad(level, chunkX, chunkZ, System.nanoTime() - started, true);
            }
            return state;
        }
        boolean[] scope = enter();
        try {
            return accelerator.getBlockState(pos);
        } finally {
            leave(scope, accelerator);
        }
    }

    /** What {@code grabChunkFast} falls back on when the chunk is not loaded: the chunk, or a stand-in for it. */
    public static LevelChunk absent(Level level, int chunkX, int chunkZ, EmptyLevelChunk standIn) {
        boolean[] scope = SCOPE.get();
        boolean worldChunk = scope[IN_BLOCK_CHANGE] && !inPlots(level, chunkX, chunkZ);
        if (worldChunk && ENABLED) {
            AVOIDED.incrementAndGet();
            scope[STAND_IN_HANDED_OUT] = true;
            return standIn;
        }
        long started = System.nanoTime();
        LevelChunk chunk = level.getChunk(chunkX, chunkZ);
        recordLoad(level, chunkX, chunkZ, System.nanoTime() - started, worldChunk);
        return chunk;
    }

    /** A ship's own chunks are not the world's: a plot chunk that is not yet visible is still there to be had. */
    private static boolean inPlots(Level level, int chunkX, int chunkZ) {
        SubLevelContainer container = SubLevelContainer.getContainer(level);
        return container != null && container.inBounds(chunkX, chunkZ);
    }

    /** Whether the fallback may hand out a stand-in, which spares building one for a fallback that loads. */
    public static boolean standInWanted() {
        return ENABLED && SCOPE.get()[IN_BLOCK_CHANGE];
    }

    public static EmptyLevelChunk newStandIn(Level level) {
        return new EmptyLevelChunk(level, new ChunkPos(0, 0),
                level.registryAccess().registryOrThrow(Registries.BIOME).getHolderOrThrow(Biomes.PLAINS));
    }

    private static boolean[] enter() {
        boolean[] scope = SCOPE.get();
        scope[IN_BLOCK_CHANGE] = true;
        SCOPES.incrementAndGet();
        return scope;
    }

    private static void leave(boolean[] scope, LevelAccelerator accelerator) {
        scope[IN_BLOCK_CHANGE] = false;
        if (scope[STAND_IN_HANDED_OUT]) {
            scope[STAND_IN_HANDED_OUT] = false;
            accelerator.clearCache();
        }
    }

    private static void recordLoad(Level level, int chunkX, int chunkZ, long nanos, boolean inBlockChange) {
        if (!inBlockChange) {
            OTHER_LOADS.incrementAndGet();
            return;
        }
        LOADS.incrementAndGet();
        LOAD_NANOS.addAndGet(nanos);
        MAX_LOAD_NANOS.accumulateAndGet(nanos, Math::max);
        if (nanos >= SLOW_NANOS) {
            LOGGER.warn("A block change in {} waited {} ms on the server thread for chunk {}",
                    level.dimension().location(), nanos / 1_000_000L, new ChunkPos(chunkX, chunkZ));
        }
    }

    /** The counters as one JSON object, for the e2e engine. */
    public static String stats() {
        return "{\"enabled\":" + ENABLED
                + ",\"lookups\":" + SCOPES.get()
                + ",\"avoided\":" + AVOIDED.get()
                + ",\"loads\":" + LOADS.get()
                + ",\"load_ms\":" + LOAD_NANOS.get() / 1_000_000L
                + ",\"max_load_ms\":" + MAX_LOAD_NANOS.get() / 1_000_000L
                + ",\"other_loads\":" + OTHER_LOADS.get() + "}";
    }
}
