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
 * Whether a structure that would start in a chunk would run into a dome or the basin it sits in. Ruins, wrecks and
 * temples from the structure mods start wherever their placement says, domes included, and came out of the
 * glass as hulls and walls with their chests lying in the streets. They also place themselves at one fixed
 * height, which on the slope of a basin buries them or leaves them hanging.
 * <p>
 * Lost Cities only answers for a point inside a sphere, and a cell's sphere always covers the cell's middle, so
 * the middles of the cells around the chunk are asked and a start within {@link #CLEARANCE} blocks of an enabled
 * sphere's centre is refused: the basin's rim is 336 blocks out (SeaFloor in the patched Lost Worlds) and a start's
 * pieces reach tens of blocks from it. Before the overworld has loaded, or without Lost Cities, nothing is refused.
 */
public final class DomeClearance {

    /** Blocks from a dome's centre inside which no structure starts: the basin's rim radius and room for a structure. */
    static final int CLEARANCE = WorldLayers.DOME_CLEARANCE;
    private static final int CHUNK_CENTRE = 8;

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

    /** Whether the chunk's centre is within {@link #CLEARANCE} blocks of the sphere's centre. */
    static boolean near(ChunkPos chunk, BlockPos sphereCentre) {
        double dx = chunk.getMinBlockX() + CHUNK_CENTRE - sphereCentre.getX();
        double dz = chunk.getMinBlockZ() + CHUNK_CENTRE - sphereCentre.getZ();
        return Math.hypot(dx, dz) <= CLEARANCE;
    }

    /** Whether a dome's basin is within {@link #CLEARANCE} blocks of the chunk's centre, so no structure may start there. */
    public static boolean reaches(ChunkPos chunk) {
        ILostCityInformation lost = information();
        if (lost == null) {
            return false;
        }
        int cellX = Math.floorDiv(chunk.getMinBlockX() + CHUNK_CENTRE, FirstAirlock.CELL);
        int cellZ = Math.floorDiv(chunk.getMinBlockZ() + CHUNK_CENTRE, FirstAirlock.CELL);
        for (int i = -1; i <= 1; i++) {
            for (int j = -1; j <= 1; j++) {
                ILostSphere sphere = lost.getSphere((cellX + i) * FirstAirlock.CELL + FirstAirlock.CELL_MIDDLE,
                        (cellZ + j) * FirstAirlock.CELL + FirstAirlock.CELL_MIDDLE);
                if (sphere != null && sphere.isEnabled() && near(chunk, sphere.getCenterPos())) {
                    return true;
                }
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

    /** The sphere of the cell a chunk lies in, if the overworld has Lost Cities' domes; null otherwise. */
    static ILostSphere sphereOfCell(ServerLevel level, ChunkPos chunk) {
        ILostCityInformation lost = level == overworld ? information() : null;
        if (lost == null) {
            return null;
        }
        int cellX = Math.floorDiv(chunk.getMinBlockX() + CHUNK_CENTRE, FirstAirlock.CELL);
        int cellZ = Math.floorDiv(chunk.getMinBlockZ() + CHUNK_CENTRE, FirstAirlock.CELL);
        return lost.getSphere(cellX * FirstAirlock.CELL + FirstAirlock.CELL_MIDDLE, cellZ * FirstAirlock.CELL + FirstAirlock.CELL_MIDDLE);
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
