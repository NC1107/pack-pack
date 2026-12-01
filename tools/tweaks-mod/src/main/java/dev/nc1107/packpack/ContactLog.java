package dev.nc1107.packpack;

import com.mojang.logging.LogUtils;
import dev.ryanhcode.sable.Sable;
import dev.ryanhcode.sable.api.physics.callback.BlockSubLevelCollisionCallback;
import dev.ryanhcode.sable.sublevel.SubLevel;
import dev.ryanhcode.sable.sublevel.system.SubLevelPhysicsSystem;
import net.minecraft.core.BlockPos;
import net.minecraft.server.level.ServerLevel;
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
 * The hits Sable reports against the relic plating, kept for the ship telemetry. Sable has no event
 * for a ship touching the sea floor; this callback is the only first-hand signal, and it runs inside
 * the physics step, so nothing here may throw or block.
 */
public final class ContactLog {
    private static final Logger LOGGER = LogUtils.getLogger();

    /** Resting contact reports a tiny closing speed every step; those only count as callbacks. */
    static final double MIN_IMPACT = 0.25;
    private static final int KEPT = 256;

    /** One reported hit: where in the world, how fast, and whether the other side was world terrain. */
    public record Contact(long tick, UUID ship, double impactVelocity, double x, double y, double z, boolean terrain) {
    }

    private static final Deque<Contact> RECENT = new ArrayDeque<>();
    private static final Map<UUID, LongAdder> COUNTS = new ConcurrentHashMap<>();
    private static final AtomicLong CALLBACKS = new AtomicLong();
    private static final AtomicLong TERRAIN_CALLBACKS = new AtomicLong();
    private static volatile boolean failed;

    public static final BlockSubLevelCollisionCallback CALLBACK = ContactLog::onCollision;

    private ContactLog() {
    }

    private static BlockSubLevelCollisionCallback.CollisionResult onCollision(BlockPos hit, @Nullable BlockPos other, Vector3d at, double impactVelocity) {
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
        return BlockSubLevelCollisionCallback.CollisionResult.NONE;
    }

    /** Sable reports the terrain block it hit as the other block too, so only a plot position means another ship. */
    private static void record(ServerLevel level, BlockPos hit, @Nullable BlockPos other, Vector3d at, double impactVelocity) {
        boolean terrain = other == null || Sable.HELPER.getContaining(level, other) == null;
        if (terrain) {
            TERRAIN_CALLBACKS.incrementAndGet();
        }
        SubLevel ship = Sable.HELPER.getContaining(level, hit);
        Vector3d world = new Vector3d(at);
        if (ship != null) {
            ship.logicalPose().transformPosition(world);
        }
        Contact contact = new Contact(level.getGameTime(), ship == null ? null : ship.getUniqueId(), impactVelocity,
                world.x, world.y, world.z, terrain);
        if (contact.ship() != null) {
            COUNTS.computeIfAbsent(contact.ship(), id -> new LongAdder()).increment();
        }
        synchronized (RECENT) {
            RECENT.addLast(contact);
            while (RECENT.size() > KEPT) {
                RECENT.removeFirst();
            }
        }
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
        CALLBACKS.set(0);
        TERRAIN_CALLBACKS.set(0);
    }
}
