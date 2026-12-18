package dev.nc1107.packpack;

import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;

/**
 * Where a dome's requisition terminal stands: in the wall of the airlock pier's landing, over the cache barrel, which the patched
 * Lost Cities puts two blocks in from the door and one to the side ({@code airlockCache}). The terminal is worked out
 * from the dome's centre and its door, so it also goes into domes generated before it existed.
 */
final class CouncilSite {
    private static final int CACHE_DEPTH = 2;

    /** The terminal's block and the way its front faces, into the pier. */
    record Spot(BlockPos pos, BlockPos barrel, Direction facing) {
    }

    private CouncilSite() {
    }

    /** The side of the dome the door is on: the axis the door is farthest from the centre along. */
    static Direction out(BlockPos centre, BlockPos door) {
        int dx = door.getX() - centre.getX();
        int dz = door.getZ() - centre.getZ();
        return Math.abs(dx) >= Math.abs(dz)
                ? (dx >= 0 ? Direction.EAST : Direction.WEST)
                : (dz >= 0 ? Direction.SOUTH : Direction.NORTH);
    }

    static Spot of(BlockPos centre, BlockPos door) {
        Direction out = out(centre, door);
        Direction side = out.getClockWise();
        BlockPos barrel = door.relative(out.getOpposite(), CACHE_DEPTH).relative(side);
        return new Spot(barrel.above(), barrel, side.getOpposite());
    }
}
