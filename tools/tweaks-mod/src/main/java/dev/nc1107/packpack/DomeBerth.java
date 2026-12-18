package dev.nc1107.packpack;

import mcjty.lostcities.api.ILostSphere;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.level.ChunkPos;
import net.minecraft.world.level.block.Blocks;
import net.minecraft.world.level.block.state.BlockState;

/**
 * The water in front of every dome's airlock pier where the start sub berths. In a warm ocean the reefs, coral and
 * Hybrid Aquatic's mounds grew on the basin's bottom there, up to her keel, and no berth near the door left her hull
 * DOCK_CLEARANCE blocks of water. The box is the one her hull sweeps over every gap check_worldgen accepts, grown by
 * that clearance (WorldLayers.BERTH_*), in the frame of the door with her bow clockwise of the way out.
 * <p>
 * Lost Cities writes its pier straight into a chunk's sections and is not held to it; every feature and structure
 * is, whichever chunk it decorates from and whether it runs before Lost Cities or after.
 */
public final class DomeBerth {

    private DomeBerth() {
    }

    /** Whether a cell lies in the berth of the airlock whose door's lower block is {@code door}, facing {@code out}. */
    static boolean within(BlockPos door, Direction out, BlockPos pos) {
        int dx = pos.getX() - door.getX();
        int dz = pos.getZ() - door.getZ();
        Direction bow = out.getClockWise();
        int along = dx * out.getStepX() + dz * out.getStepZ();
        int across = dx * bow.getStepX() + dz * bow.getStepZ();
        int up = pos.getY() - door.getY();
        return along >= WorldLayers.BERTH_NEAR && along <= WorldLayers.BERTH_FAR
                && across >= WorldLayers.BERTH_AFT && across <= WorldLayers.BERTH_FORE
                && up >= WorldLayers.BERTH_BELOW && up <= WorldLayers.BERTH_ABOVE;
    }

    /**
     * Whether a write during worldgen would replace water in a dome's berth. Only water is kept, so whatever Lost
     * Cities set there itself, the pier's ladder and the glass, can still be corrected by it.
     */
    public static boolean guards(ServerLevel level, BlockPos pos, BlockState current) {
        int up = pos.getY() - WorldLayers.AIRLOCK_DOOR_Y;
        if (up < WorldLayers.BERTH_BELOW || up > WorldLayers.BERTH_ABOVE || !current.is(Blocks.WATER)) {
            return false;
        }
        ILostSphere sphere = DomeClearance.sphereOfCell(level, new ChunkPos(pos));
        if (sphere == null || !sphere.isEnabled() || sphere.getCenterPos() == null || sphere.getAirlockDoor() == null) {
            return false;
        }
        BlockPos door = sphere.getAirlockDoor();
        return within(door, CouncilSite.out(sphere.getCenterPos(), door), pos);
    }
}
