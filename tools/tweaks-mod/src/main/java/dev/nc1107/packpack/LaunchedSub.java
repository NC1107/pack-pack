package dev.nc1107.packpack;

import com.mojang.logging.LogUtils;
import dev.ryanhcode.sable.sublevel.ServerSubLevel;
import net.minecraft.nbt.CompoundTag;
import net.minecraft.nbt.Tag;
import net.minecraft.server.MinecraftServer;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.phys.Vec3;
import net.neoforged.bus.api.SubscribeEvent;
import net.neoforged.fml.common.EventBusSubscriber;
import net.neoforged.neoforge.event.tick.ServerTickEvent;
import org.joml.Vector3dc;
import org.slf4j.Logger;

import java.util.HashSet;
import java.util.List;
import java.util.Optional;
import java.util.Set;
import java.util.UUID;

/**
 * Remembers the ship the start sub became when the helm launched her, and where she was last seen, in the
 * {@code launched} compound of the command storage packpack:start. The start's own spot is open water after the
 * launch, so a player who dies and wakes in the escape pod has to be told that the sub left and where she is now, and
 * a ship that has unloaded (nobody near her) can only be found from what was written down while she was loaded.
 */
@EventBusSubscriber(modid = PackPackTweaks.MOD_ID)
public final class LaunchedSub {
    private static final Logger LOGGER = LogUtils.getLogger();
    static final String KEY = "launched";
    private static final String SHIP = "ship";
    private static final String X = "x";
    private static final String Y = "y";
    private static final String Z = "z";
    private static final int TRACK_TICKS = 20;
    private static final int GIVE_UP_TICKS = 100;
    /** A ship that has not moved this far since the last note is not written again, so a parked one costs nothing. */
    private static final double MOVED = 1.0;

    /** What is known of the launched ship: her id, where she was last seen if ever, and whether that is where she is now. */
    public record Launched(UUID ship, Optional<Vec3> position, boolean live) {
    }

    private LaunchedSub() {
    }

    /** The ids of the ships the level has now, taken before the assembly so that the one it makes can be told apart. */
    static Set<UUID> shipIds(ServerLevel level) {
        Set<UUID> ids = new HashSet<>();
        for (ServerSubLevel ship : ShipSense.select(level, Vec3.ZERO, "all")) {
            ids.add(ship.getUniqueId());
        }
        return ids;
    }

    /** The ships the level has that were not there before: what an assembly made. */
    static List<ServerSubLevel> appeared(ServerLevel level, Set<UUID> before) {
        return ShipSense.select(level, Vec3.ZERO, "all").stream().filter(ship -> !before.contains(ship.getUniqueId())).toList();
    }

    /** A launch whose ship has not shown up yet: Sable makes it a tick or so after the assemble command. */
    private record Pending(ServerLevel level, Set<UUID> before, long giveUp) {
    }

    private static volatile Pending pending;

    /** Notes the ship the launch has just made: the one that was not there before, nearest the start if there are several. */
    static void record(ServerLevel level, Set<UUID> before) {
        pending = new Pending(level, before, level.getGameTime() + GIVE_UP_TICKS);
        resolvePending();
    }

    private static void resolvePending() {
        Pending launch = pending;
        if (launch == null) {
            return;
        }
        ServerLevel level = launch.level();
        Vec3 origin = StartStorage.origin(level).getCenter();
        for (ServerSubLevel ship : ShipSense.select(level, origin, "all")) {
            if (!launch.before().contains(ship.getUniqueId())) {
                write(level.getServer(), ship.getUniqueId(), position(ship));
                LOGGER.info("The launch made ship {} at {}", ship.getUniqueId(), position(ship));
                pending = null;
                return;
            }
        }
        if (level.getGameTime() > launch.giveUp()) {
            LOGGER.warn("The launch made no new ship near {} within {} ticks", origin, GIVE_UP_TICKS);
            pending = null;
        }
    }

    /** The launched ship, or empty if the world has no launch on record. */
    public static Optional<Launched> locate(ServerLevel level) {
        CompoundTag note = note(level.getServer());
        UUID id = shipId(note);
        if (id == null) {
            return Optional.empty();
        }
        Optional<ServerSubLevel> loaded = ShipSense.select(level, Vec3.ZERO, id.toString()).stream().findFirst();
        if (loaded.isPresent()) {
            return Optional.of(new Launched(id, Optional.of(position(loaded.get())), true));
        }
        return Optional.of(new Launched(id, remembered(note), false));
    }

    @SubscribeEvent
    public static void onServerTick(ServerTickEvent.Post event) {
        MinecraftServer server = event.getServer();
        resolvePending();
        if (server.getTickCount() % TRACK_TICKS != 0) {
            return;
        }
        CompoundTag note = note(server);
        if (shipId(note) == null) {
            return;
        }
        ServerLevel level = server.overworld();
        ShipSense.select(level, Vec3.ZERO, note.getString(SHIP)).stream().findFirst().ifPresent(ship -> {
            Vec3 now = position(ship);
            if (remembered(note).map(before -> before.distanceTo(now) >= MOVED).orElse(true)) {
                write(server, ship.getUniqueId(), now);
            }
        });
    }

    /** Stored as text so a person reading the storage can match it against the ship's id in the telemetry. */
    private static UUID shipId(CompoundTag note) {
        return note.contains(SHIP, Tag.TAG_STRING) ? ShipSense.parseUuid(note.getString(SHIP)) : null;
    }

    private static Vec3 position(ServerSubLevel ship) {
        Vector3dc at = ship.logicalPose().position();
        return new Vec3(at.x(), at.y(), at.z());
    }

    private static CompoundTag note(MinecraftServer server) {
        CompoundTag storage = server.getCommandStorage().get(StartStorage.ID);
        return storage.contains(KEY, Tag.TAG_COMPOUND) ? storage.getCompound(KEY) : new CompoundTag();
    }

    private static Optional<Vec3> remembered(CompoundTag note) {
        if (!note.contains(X, Tag.TAG_ANY_NUMERIC) || !note.contains(Y, Tag.TAG_ANY_NUMERIC) || !note.contains(Z, Tag.TAG_ANY_NUMERIC)) {
            return Optional.empty();
        }
        return Optional.of(new Vec3(note.getDouble(X), note.getDouble(Y), note.getDouble(Z)));
    }

    private static void write(MinecraftServer server, UUID ship, Vec3 at) {
        CompoundTag storage = server.getCommandStorage().get(StartStorage.ID).copy();
        CompoundTag note = new CompoundTag();
        note.putString(SHIP, ship.toString());
        note.putDouble(X, at.x);
        note.putDouble(Y, at.y);
        note.putDouble(Z, at.z);
        storage.put(KEY, note);
        server.getCommandStorage().set(StartStorage.ID, storage);
    }
}
