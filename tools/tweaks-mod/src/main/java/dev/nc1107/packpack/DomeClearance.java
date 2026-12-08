package dev.nc1107.packpack;

import java.util.function.Function;
import mcjty.lostcities.api.ILostCities;
import mcjty.lostcities.api.ILostCityInformation;
import mcjty.lostcities.api.ILostSphere;
import net.minecraft.core.BlockPos;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.level.ChunkPos;
import net.minecraft.world.level.Level;
import net.neoforged.bus.api.SubscribeEvent;
import net.neoforged.fml.InterModComms;
import net.neoforged.fml.event.lifecycle.InterModEnqueueEvent;
import net.neoforged.neoforge.event.server.ServerStoppedEvent;
import net.neoforged.neoforge.event.level.LevelEvent;

/**
 * Whether a structure that would start in a chunk would run into a dome. Ruins, wrecks and temples
 * from the structure mods start wherever their placement says, domes included, and came out of the
 * glass as hulls and walls with their chests lying in the streets.
 * <p>
 * Lost Cities only says whether a point is inside a sphere, so the chunk's centre and a ring of
 * eight points {@link #MARGIN} blocks around it are asked about: a start that close to the glass
 * is refused, since its pieces reach tens of blocks from the start. Before the overworld has
 * loaded, or without Lost Cities, nothing is refused.
 */
public final class DomeClearance {

    /** Blocks from a chunk's centre to the ring of points; a dome's radius is 62 or more. */
    static final int MARGIN = 64;
    private static final int CHUNK_CENTRE = 8;
    private static final int RING_POINTS = 8;

    private static volatile ILostCities lostCities;
    private static volatile ServerLevel overworld;
    private static volatile ILostCityInformation information;

    private DomeClearance() {
    }

    static void requestLostCities(InterModEnqueueEvent event) {
        InterModComms.sendTo(ILostCities.LOSTCITIES, ILostCities.GET_LOST_CITIES,
                () -> (Function<ILostCities, Void>) api -> {
                    lostCities = api;
                    return null;
                });
    }

    @SubscribeEvent
    public static void onLevelLoad(LevelEvent.Load event) {
        if (event.getLevel() instanceof ServerLevel level && level.dimension() == Level.OVERWORLD) {
            overworld = level;
            information = null;
        }
    }

    @SubscribeEvent
    public static void onServerStopped(ServerStoppedEvent event) {
        overworld = null;
        information = null;
    }

    /** The block positions to ask Lost Cities about for a structure starting in this chunk: the centre first. */
    static int[][] samplePoints(ChunkPos chunk, int margin) {
        int centreX = chunk.getMinBlockX() + CHUNK_CENTRE;
        int centreZ = chunk.getMinBlockZ() + CHUNK_CENTRE;
        int[][] points = new int[RING_POINTS + 1][];
        points[0] = new int[]{centreX, centreZ};
        for (int i = 0; i < RING_POINTS; i++) {
            double angle = 2 * Math.PI * i / RING_POINTS;
            points[i + 1] = new int[]{centreX + (int) Math.round(margin * Math.cos(angle)),
                    centreZ + (int) Math.round(margin * Math.sin(angle))};
        }
        return points;
    }

    /** Whether a dome is within {@link #MARGIN} blocks of the chunk's centre, so no structure may start there. */
    public static boolean reaches(ChunkPos chunk) {
        ILostCityInformation lost = information();
        if (lost == null) {
            return false;
        }
        for (int[] point : samplePoints(chunk, MARGIN)) {
            ILostSphere sphere = lost.getSphere(point[0], point[1]);
            if (sphere != null && sphere.isEnabled()) {
                return true;
            }
        }
        return false;
    }

    /** Whether a block is under a dome's glass, its buried half included: the dome keeps the sea out there. */
    public static boolean inside(ServerLevel level, BlockPos pos) {
        ILostCityInformation lost = level == overworld ? information() : null;
        ILostSphere sphere = lost == null ? null : lost.getSphere(pos.getX(), pos.getZ());
        if (sphere == null || !sphere.isEnabled() || sphere.getCenterPos() == null) {
            return false;
        }
        double radius = sphere.getRadius();
        return sphere.getCenterPos().distSqr(pos) <= radius * radius;
    }

    private static ILostCityInformation information() {
        ILostCityInformation known = information;
        if (known == null) {
            ILostCities api = lostCities;
            ServerLevel level = overworld;
            if (api == null || level == null) {
                return null;
            }
            known = api.getLostInfo(level);
            information = known;
        }
        return known;
    }
}
