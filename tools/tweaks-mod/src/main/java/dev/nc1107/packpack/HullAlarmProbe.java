package dev.nc1107.packpack;

import com.mojang.logging.LogUtils;
import dev.ryanhcode.sable.api.sublevel.ServerSubLevelContainer;
import dev.ryanhcode.sable.api.sublevel.SubLevelContainer;
import dev.ryanhcode.sable.sublevel.ServerSubLevel;
import net.minecraft.core.BlockPos;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.phys.Vec3;
import net.neoforged.bus.api.SubscribeEvent;
import net.neoforged.fml.common.EventBusSubscriber;
import net.neoforged.neoforge.event.PlayLevelSoundEvent;
import org.joml.Vector3d;
import org.slf4j.Logger;

import java.util.Locale;

/**
 * Test only: every hull alarm the server sends out, logged with the cracked block it came from, found again from the
 * sound's world position through the ship's pose at that moment. A server run has no ears, so the scenario reads where
 * the sound went from here, on the path that hands it to the players in range.
 */
@EventBusSubscriber(modid = PackPackTweaks.MOD_ID)
public final class HullAlarmProbe {
    private static final Logger LOGGER = LogUtils.getLogger();

    private HullAlarmProbe() {
    }

    @SubscribeEvent
    public static void onSound(PlayLevelSoundEvent.AtPosition event) {
        if (!Boolean.getBoolean(LaunchProbe.PROPERTY) || !(event.getLevel() instanceof ServerLevel level) || event.getSound() == null) {
            return;
        }
        ResourceLocation sound = event.getSound().value().getLocation();
        if (!sound.getNamespace().equals(PackPackTweaks.MOD_ID) || !sound.getPath().startsWith("hull.")) {
            return;
        }
        ServerSubLevelContainer container = SubLevelContainer.getContainer(level);
        if (container == null) {
            return;
        }
        Vec3 at = event.getPosition();
        double best = Double.MAX_VALUE;
        BlockPos bestCell = null;
        ServerSubLevel bestShip = null;
        for (ServerSubLevel ship : container.getAllSubLevels()) {
            Vector3d local = ship.logicalPose().transformPositionInverse(new Vector3d(at.x, at.y, at.z));
            BlockPos cell = BlockPos.containing(local.x, local.y, local.z);
            for (BlockPos near : BlockPos.betweenClosed(cell.offset(-1, -1, -1), cell.offset(1, 1, 1))) {
                if (DeepSeas.crackLevel(ship.getUniqueId(), near) > 0) {
                    double d = local.distance(near.getX() + 0.5, near.getY() + 0.5, near.getZ() + 0.5);
                    if (d < best) {
                        best = d;
                        bestCell = near.immutable();
                        bestShip = ship;
                    }
                }
            }
        }
        if (bestCell == null) {
            LOGGER.info("Hull alarm heard: {} volume {} at {}, no cracked block within a block of it", sound, event.getNewVolume(),
                    String.format(Locale.ROOT, "%.2f %.2f %.2f", at.x, at.y, at.z));
            return;
        }
        LOGGER.info("Hull alarm heard: {} volume {} at {}, {} m from cracked block {} (level {}) of ship {}", sound,
                event.getNewVolume(), String.format(Locale.ROOT, "%.2f %.2f %.2f", at.x, at.y, at.z),
                String.format(Locale.ROOT, "%.2f", best), bestCell.toShortString(),
                DeepSeas.crackLevel(bestShip.getUniqueId(), bestCell), bestShip.getUniqueId());
    }
}
