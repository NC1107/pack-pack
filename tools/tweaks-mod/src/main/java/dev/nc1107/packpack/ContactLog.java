package dev.nc1107.packpack;

import com.mojang.logging.LogUtils;
import dev.ryanhcode.sable.Sable;
import dev.ryanhcode.sable.api.physics.callback.BlockSubLevelCollisionCallback;
import dev.ryanhcode.sable.sublevel.SubLevel;
import dev.ryanhcode.sable.sublevel.system.SubLevelPhysicsSystem;
import net.minecraft.core.BlockPos;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.level.chunk.LevelChunk;
import org.jetbrains.annotations.Nullable;
import org.joml.Vector3d;
import org.slf4j.Logger;

import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Deque;
import java.util.List;
import java.util.UUID;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.atomic.AtomicLong;
import java.util.concurrent.atomic.LongAdder;

/**
 * The hits Sable reports against the ship's blocks, kept for the ship telemetry. Sable has no event
 * for a ship touching the sea floor; its collision callback is the only first-hand signal, and it runs
 * inside the physics step, so nothing here may throw or block.
 *
 * <p>Sable only calls back blocks that carry a callback. The relic blocks bring {@link #CALLBACK}, and
 * on a server started with {@link #EVERY_BLOCK_PROPERTY} the mixin on the collider bakery wraps the callback of every
 * other block state in {@link #around}, so a propeller, a Create part or a pane of glass from another mod is heard too. A ship's block is reported
 * when the callback on it fires; the same contact reported from the terrain block's side is not a second
 * contact.
 */
public final class ContactLog {
    private static final Logger LOGGER = LogUtils.getLogger();

    /** Resting contact reports a tiny closing speed every step; those only count as callbacks. */
    static final double MIN_IMPACT = 0.25;
    private static final int KEPT = 256;

    /**
     * One reported hit: where in the world, how fast, whether the other side was world terrain, the ship's block that
     * was hit (its plot cell and id) and the other block (its position and id, null when Sable named none).
     */
    public record Contact(long tick, UUID ship, double impactVelocity, double x, double y, double z, boolean terrain,
                          BlockPos cell, String block, BlockPos world, String worldBlock) {
        public Contact(long tick, UUID ship, double impactVelocity, double x, double y, double z, boolean terrain) {
            this(tick, ship, impactVelocity, x, y, z, terrain, null, null, null, null);
        }
    }

    private static final Deque<Contact> RECENT = new ArrayDeque<>();
    private static final Map<UUID, LongAdder> COUNTS = new ConcurrentHashMap<>();
    private static final Map<UUID, Contact> FIRST = new ConcurrentHashMap<>();
    private static final AtomicLong CALLBACKS = new AtomicLong();
    private static final AtomicLong TERRAIN_CALLBACKS = new AtomicLong();
    private static volatile boolean failed;

    public static final BlockSubLevelCollisionCallback CALLBACK = ContactLog::onCollision;

    private ContactLog() {
    }

    private static BlockSubLevelCollisionCallback.CollisionResult onCollision(BlockPos hit, @Nullable BlockPos other, Vector3d at, double impactVelocity) {
        log(hit, other, at, impactVelocity);
        return BlockSubLevelCollisionCallback.CollisionResult.NONE;
    }

    private static void log(BlockPos hit, @Nullable BlockPos other, Vector3d at, double impactVelocity) {
        try {
            CALLBACKS.incrementAndGet();
            SubLevelPhysicsSystem system = SubLevelPhysicsSystem.getCurrentlySteppingSystem();
            if (system != null && Math.abs(impactVelocity) >= MIN_IMPACT) {
                record(system.getLevel(), hit, other, at, impactVelocity);
            }
        } catch (RuntimeException e) {
            if (!failed) {
                failed = true;
                LOGGER.error("Recording a ship contact failed; further failures are not logged", e);
            }
        }
    }

    /** The JVM property that turns on hearing every block state, for the e2e harness's servers. */
    public static final String EVERY_BLOCK_PROPERTY = "packpack.contactsAll";

    /**
     * The callback to bake into a block state's collider. Hearing every state costs a native-to-Java call for every
     * contact point of terrain and ship alike (the collider is shared by both, so the bake cannot tell them apart), about
     * 1.4 ms a server tick while the hull rests on the floor, which the telemetry needs and a player's game does not.
     * Without {@link #EVERY_BLOCK_PROPERTY} a state keeps the callback it brought itself, and the relic blocks still log.
     */
    public static @Nullable BlockSubLevelCollisionCallback callbackFor(@Nullable BlockSubLevelCollisionCallback own, boolean everyBlock) {
        return everyBlock ? around(own) : own;
    }

    public static boolean hearsEveryBlock() {
        return Boolean.getBoolean(EVERY_BLOCK_PROPERTY);
    }

    /**
     * The callback a block state gets: this log first, then what the block brought itself (a bell's ring, a fragile
     * block's break), whose answer stands. A block with none gets the log alone.
     */
    public static BlockSubLevelCollisionCallback around(@Nullable BlockSubLevelCollisionCallback own) {
        if (own == null || own == CALLBACK) {
            return CALLBACK;
        }
        return (hit, other, at, impactVelocity) -> {
            log(hit, other, at, impactVelocity);
            return own.sable$onCollision(hit, other, at, impactVelocity);
        };
    }

    /** Sable reports the terrain block it hit as the other block too, so only a plot position means another ship. */
    private static void record(ServerLevel level, BlockPos hit, @Nullable BlockPos other, Vector3d at, double impactVelocity) {
        SubLevel ship = Sable.HELPER.getContaining(level, hit);
        if (ship == null) {
            return;
        }
        boolean terrain = other == null || Sable.HELPER.getContaining(level, other) == null;
        if (terrain) {
            TERRAIN_CALLBACKS.incrementAndGet();
        }
        Vector3d world = new Vector3d(at);
        ship.logicalPose().transformPosition(world);
        BlockPos worldBlock = terrain ? other : null;
        Contact contact = new Contact(level.getGameTime(), ship.getUniqueId(), impactVelocity, world.x, world.y, world.z, terrain,
                hit.immutable(), blockAt(level, hit), worldBlock == null ? null : worldBlock.immutable(),
                worldBlock == null ? null : blockAt(level, worldBlock));
        RamDamage.heard(level, contact.ship(), hit, impactVelocity);
        COUNTS.computeIfAbsent(contact.ship(), id -> new LongAdder()).increment();
        FIRST.putIfAbsent(contact.ship(), contact);
        synchronized (RECENT) {
            RECENT.addLast(contact);
            while (RECENT.size() > KEPT) {
                RECENT.removeFirst();
            }
        }
    }

    /** The id of the block at a position of a loaded chunk, "unloaded" otherwise: the physics thread must never load a chunk. */
    private static String blockAt(ServerLevel level, BlockPos pos) {
        LevelChunk chunk = level.getChunkSource().getChunkNow(pos.getX() >> 4, pos.getZ() >> 4);
        return chunk == null ? "unloaded" : BuiltInRegistries.BLOCK.getKey(chunk.getBlockState(pos).getBlock()).toString();
    }

    /** Every callback since the server started, hits of any speed. */
    public static long callbacks() {
        return CALLBACKS.get();
    }

    /** The hits above {@link #MIN_IMPACT} against terrain since the server started. */
    public static long terrainCallbacks() {
        return TERRAIN_CALLBACKS.get();
    }

    /** The newest contacts of one ship, oldest first. */
    public static List<Contact> last(UUID ship, int count) {
        List<Contact> mine = new ArrayList<>();
        synchronized (RECENT) {
            for (Contact c : RECENT) {
                if (ship.equals(c.ship())) {
                    mine.add(c);
                }
            }
        }
        return mine.subList(Math.max(0, mine.size() - count), mine.size());
    }

    /** The earliest contact of one ship since the server started or the last {@link #startWindow()}, or null. */
    public static @Nullable Contact first(UUID ship) {
        return FIRST.get(ship);
    }

    /** Forget the first contacts, so the next one of each ship is the first of a new window. The counts go on. */
    public static void startWindow() {
        FIRST.clear();
    }

    /** The hits of one ship above {@link #MIN_IMPACT} since the server started. */
    public static long count(UUID ship) {
        LongAdder n = COUNTS.get(ship);
        return n == null ? 0 : n.sum();
    }

    public static void clear() {
        synchronized (RECENT) {
            RECENT.clear();
        }
        COUNTS.clear();
        FIRST.clear();
        CALLBACKS.set(0);
        TERRAIN_CALLBACKS.set(0);
    }
}
