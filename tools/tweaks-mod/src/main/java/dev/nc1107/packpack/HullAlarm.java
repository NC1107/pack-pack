package dev.nc1107.packpack;

import com.mojang.logging.LogUtils;
import dev.ryanhcode.sable.api.sublevel.ServerSubLevelContainer;
import dev.ryanhcode.sable.api.sublevel.SubLevelContainer;
import dev.ryanhcode.sable.companion.math.BoundingBox3ic;
import dev.ryanhcode.sable.sublevel.ServerSubLevel;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.core.particles.ParticleOptions;
import net.minecraft.core.particles.ParticleTypes;
import net.minecraft.core.registries.Registries;
import net.minecraft.network.chat.Component;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.sounds.SoundEvent;
import net.minecraft.sounds.SoundSource;
import net.neoforged.bus.api.IEventBus;
import net.neoforged.bus.api.SubscribeEvent;
import net.neoforged.fml.common.EventBusSubscriber;
import net.neoforged.neoforge.event.server.ServerStoppingEvent;
import net.neoforged.neoforge.event.tick.ServerTickEvent;
import net.neoforged.neoforge.registries.DeferredHolder;
import net.neoforged.neoforge.registries.DeferredRegister;
import org.joml.Vector3d;
import org.slf4j.Logger;

import java.util.ArrayList;
import java.util.Iterator;
import java.util.List;
import java.util.Locale;
import java.util.UUID;

/**
 * What the crew hears and sees when a ram cracks the hull. Deep Seas cracks a block a ram hits without a sound and
 * shows only its crack overlay, which is easy to miss from inside, so the crack bangs at the cracked block itself, a
 * mono sound at the block's face toward the cabin that the client places in stereo and that its subtitle points to,
 * the action bar names the side, and the face drips for a while.
 */
@EventBusSubscriber(modid = PackPackTweaks.MOD_ID)
public final class HullAlarm {
    private static final Logger LOGGER = LogUtils.getLogger();
    private static final DeferredRegister<SoundEvent> SOUNDS = DeferredRegister.create(Registries.SOUND_EVENT, PackPackTweaks.MOD_ID);
    static final DeferredHolder<SoundEvent, SoundEvent> CRACK = SOUNDS.register("hull.crack", SoundEvent::createVariableRangeEvent);
    static final DeferredHolder<SoundEvent, SoundEvent> LAST_CRACK = SOUNDS.register("hull.last_crack",
            SoundEvent::createVariableRangeEvent);

    /** Above 1 a sound's volume is its reach (16 blocks a unit), not its loudness: a plate at its last crack carries further. */
    static final float CRACK_VOLUME = 2.0f;
    static final float LAST_CRACK_VOLUME = 4.0f;
    /** Far enough from the middle of the block to be in the cabin's air rather than in the plate. */
    private static final double FACE = 0.52;
    static final int MARK_TICKS = 30 * 20;
    private static final int MARK_EVERY = 10;
    private static final int DRIPS = 4;
    private static final double DRIP_SPREAD = 0.3;

    private static final class Mark {
        final ServerLevel level;
        final UUID ship;
        final BlockPos cell;
        long until;
        int shown;

        Mark(ServerLevel level, UUID ship, BlockPos cell, long until) {
            this.level = level;
            this.ship = ship;
            this.cell = cell;
            this.until = until;
        }
    }

    private static final List<Mark> MARKS = new ArrayList<>();

    private HullAlarm() {
    }

    static void register(IEventBus modBus) {
        SOUNDS.register(modBus);
    }

    /**
     * A ram has cracked {@code damaged} around the block it hit. {@code lastCrack} is a plate left at its last crack,
     * which is louder and carries further than a first crack.
     */
    static void sound(ServerLevel level, UUID id, BlockPos hit, List<BlockPos> damaged, boolean lastCrack) {
        ServerSubLevelContainer container = SubLevelContainer.getContainer(level);
        if (container == null || !(container.getSubLevel(id) instanceof ServerSubLevel ship)) {
            return;
        }
        Vector3d at = face(level, ship, hit);
        SoundEvent sound = (lastCrack ? LAST_CRACK : CRACK).get();
        float pitch = 0.9f + level.random.nextFloat() * 0.2f;
        level.playSound(null, at.x, at.y, at.z, sound, SoundSource.BLOCKS, lastCrack ? LAST_CRACK_VOLUME : CRACK_VOLUME, pitch);
        HullSide side = side(ship, hit);
        LOGGER.info("Ram alarm: ship {} {} at {} for {}, the {}", id, sound.getLocation(),
                String.format(Locale.ROOT, "%.2f %.2f %.2f", at.x, at.y, at.z), hit.toShortString(), side.words());
        long until = level.getGameTime() + MARK_TICKS;
        for (BlockPos cell : damaged) {
            DeepSeas.pop(level, ship, cell, lastCrack ? 1.0f : 0.6f);
            MARKS.stream().filter(m -> m.ship.equals(id) && m.cell.equals(cell)).findFirst()
                    .ifPresentOrElse(m -> m.until = until, () -> MARKS.add(new Mark(level, id, cell.immutable(), until)));
        }
        Component where = name(side);
        Component message = Component.translatable(lastCrack ? "message.packpack_tweaks.ram.last_crack" : "message.packpack_tweaks.ram.cracked",
                where);
        for (ServerPlayer player : level.players()) {
            if (LaunchGuard.aboard(ship, player)) {
                player.displayClientMessage(message, true);
            }
        }
    }

    static HullSide side(ServerSubLevel ship, BlockPos cell) {
        BoundingBox3ic b = ship.getPlot().getBoundingBox();
        return HullSide.of(cell.getX(), cell.getY(), cell.getZ(), b.minX(), b.minY(), b.minZ(), b.maxX(), b.maxY(), b.maxZ());
    }

    private static Component name(HullSide side) {
        Component end = Component.translatable("packpack_tweaks.hull_side." + side.end());
        if (side.side() == null) {
            return end;
        }
        Component other = Component.translatable("packpack_tweaks.hull_side." + side.side());
        return side.side().equals("port") || side.side().equals("starboard")
                ? Component.translatable("packpack_tweaks.hull_side.beside", other, end)
                : Component.translatable("packpack_tweaks.hull_side.along", end, other);
    }

    /**
     * The face of a hull block toward the ship's own air, where the crew is, in the world as the ship sits now. A block
     * with no face to the inside, deep in a bow, uses its face to the sea, where a diver would look for it.
     */
    private static Vector3d face(ServerLevel level, ServerSubLevel ship, BlockPos cell) {
        Direction toward = inward(level, ship.getUniqueId(), cell);
        if (toward == null) {
            toward = outward(ship.getUniqueId(), cell);
        }
        Vector3d local = new Vector3d(cell.getX() + 0.5, cell.getY() + 0.5, cell.getZ() + 0.5);
        if (toward != null) {
            local.add(toward.getStepX() * FACE, toward.getStepY() * FACE, toward.getStepZ() * FACE);
        }
        return ship.logicalPose().transformPosition(local);
    }

    private static Direction inward(ServerLevel level, UUID ship, BlockPos cell) {
        for (Direction direction : Direction.values()) {
            BlockPos next = cell.relative(direction);
            if (level.getBlockState(next).getCollisionShape(level, next).isEmpty() && DeepSeas.withinShip(ship, next)) {
                return direction;
            }
        }
        return null;
    }

    private static Direction outward(UUID ship, BlockPos cell) {
        for (Direction direction : Direction.values()) {
            if (!DeepSeas.withinShip(ship, cell.relative(direction))) {
                return direction;
            }
        }
        return null;
    }

    @SubscribeEvent
    public static void onTick(ServerTickEvent.Post event) {
        if (MARKS.isEmpty() || event.getServer().getTickCount() % MARK_EVERY != 0) {
            return;
        }
        for (Iterator<Mark> it = MARKS.iterator(); it.hasNext(); ) {
            Mark mark = it.next();
            ServerSubLevelContainer container = SubLevelContainer.getContainer(mark.level);
            boolean gone = container == null || !(container.getSubLevel(mark.ship) instanceof ServerSubLevel);
            if (gone || mark.level.getGameTime() >= mark.until || DeepSeas.crackLevel(mark.ship, mark.cell) == 0) {
                LOGGER.info("Ram mark: ship {} cell {} shown {} times", mark.ship, mark.cell.toShortString(), mark.shown);
                it.remove();
                continue;
            }
            ServerSubLevel ship = (ServerSubLevel) container.getSubLevel(mark.ship);
            boolean inside = inward(mark.level, mark.ship, mark.cell) != null;
            ParticleOptions drip = inside ? ParticleTypes.DRIPPING_WATER : ParticleTypes.BUBBLE;
            Vector3d at = face(mark.level, ship, mark.cell);
            mark.level.sendParticles(drip, at.x, at.y, at.z, DRIPS, DRIP_SPREAD, DRIP_SPREAD, DRIP_SPREAD, 0.0);
            mark.shown++;
        }
    }

    @SubscribeEvent
    public static void onServerStopping(ServerStoppingEvent event) {
        MARKS.clear();
    }
}
