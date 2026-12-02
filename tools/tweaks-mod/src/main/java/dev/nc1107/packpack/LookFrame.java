package dev.nc1107.packpack;

import java.util.function.UnaryOperator;
import org.joml.Vector3d;

/**
 * The cell a player's feet are in, in the frame the look reads (see {@link AgentLook}): the world's, or the ship's own,
 * which is where its blocks really are (its plot). A world position becomes a ship-local one through the ship's pose.
 */
final class LookFrame {
    /** The same nudge the rescue uses so a player standing exactly on a floor is in the cell above it. */
    private static final double FEET_NUDGE = 0.01;

    private LookFrame() {
    }

    record Cell(int x, int y, int z) {
    }

    static Cell feetCell(Vector3d point) {
        return new Cell((int) Math.floor(point.x), (int) Math.floor(point.y + FEET_NUDGE), (int) Math.floor(point.z));
    }

    /** The cell of a world position seen through a pose's inverse; no pose is the world frame itself. */
    static Cell feetCell(Vector3d world, UnaryOperator<Vector3d> toShipLocal) {
        return feetCell(toShipLocal == null ? world : toShipLocal.apply(new Vector3d(world)));
    }
}
