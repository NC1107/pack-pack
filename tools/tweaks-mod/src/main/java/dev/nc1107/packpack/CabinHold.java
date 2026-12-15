package dev.nc1107.packpack;

import dev.ryanhcode.sable.api.sublevel.ServerSubLevelContainer;
import dev.ryanhcode.sable.api.sublevel.SubLevelContainer;
import net.minecraft.core.BlockPos;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.TicketType;
import net.minecraft.world.level.ChunkPos;
import net.minecraft.world.level.chunk.status.ChunkStatus;
import net.minecraft.world.phys.Vec3;

import java.util.ArrayList;
import java.util.Comparator;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;

/**
 * Holds the chunks around the launched sub while a dead player's respawn needs her cabin, so that a sub nobody is near
 * is loaded for that moment and let go again afterwards. The tickets are the pack's own type, so letting them go can
 * never take a forceload someone else set. The tickets time out after two minutes, so a player who stays on the death
 * screen cannot pin the chunks forever.
 */
final class CabinHold {
    private static final int HOLD_TICKS = 2 * 60 * 20;
    private static final TicketType<ChunkPos> TICKET = TicketType.create("packpack_cabin", Comparator.comparingLong(ChunkPos::toLong), HOLD_TICKS);
    private static final int TICKET_DISTANCE = 2;
    private static final int REACH_CHUNKS = 1;

    private record Held(ServerLevel level, List<ChunkPos> chunks, long expiresAt) {
    }

    private static final Map<UUID, Held> HELD = new ConcurrentHashMap<>();

    private CabinHold() {
    }

    /** Takes the chunks around a point for a player and loads them now, so the ship is there when the respawn looks. */
    static void take(UUID player, ServerLevel level, Vec3 around) {
        List<ChunkPos> chunks = request(player, level, around);
        for (ChunkPos chunk : chunks) {
            level.getChunk(chunk.x, chunk.z, ChunkStatus.FULL, true);
        }
        ((ServerSubLevelContainer) SubLevelContainer.getContainer(level)).getHoldingChunkMap().processChanges();
    }

    /** Asks for the chunks around a point to be held and leaves their loading to the next ticks, so nothing waits for them. */
    static List<ChunkPos> request(UUID player, ServerLevel level, Vec3 around) {
        Held existing = HELD.get(player);
        if (existing != null) {
            if (level.getGameTime() < existing.expiresAt()) {
                return existing.chunks();
            }
            release(player);
        }
        ChunkPos centre = new ChunkPos(BlockPos.containing(around));
        List<ChunkPos> chunks = new ArrayList<>();
        for (int dx = -REACH_CHUNKS; dx <= REACH_CHUNKS; dx++) {
            for (int dz = -REACH_CHUNKS; dz <= REACH_CHUNKS; dz++) {
                ChunkPos chunk = new ChunkPos(centre.x + dx, centre.z + dz);
                level.getChunkSource().addRegionTicket(TICKET, chunk, TICKET_DISTANCE, chunk);
                chunks.add(chunk);
            }
        }
        HELD.put(player, new Held(level, chunks, level.getGameTime() + HOLD_TICKS));
        return chunks;
    }

    /** Whether every chunk held for the player is loaded in full. */
    static boolean loaded(UUID player) {
        Held held = HELD.get(player);
        return held != null && held.chunks().stream().allMatch(chunk -> held.level().getChunkSource().getChunkNow(chunk.x, chunk.z) != null);
    }

    static void release(UUID player) {
        Held held = HELD.remove(player);
        if (held != null) {
            for (ChunkPos chunk : held.chunks()) {
                held.level().getChunkSource().removeRegionTicket(TICKET, chunk, TICKET_DISTANCE, chunk);
            }
        }
    }

    static int holding() {
        HELD.entrySet().removeIf(entry -> entry.getValue().level().getGameTime() >= entry.getValue().expiresAt());
        return HELD.size();
    }
}
