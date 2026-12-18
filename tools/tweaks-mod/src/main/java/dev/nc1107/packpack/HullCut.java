package dev.nc1107.packpack;

import java.util.List;
import java.util.Set;
import java.util.function.Predicate;
import java.util.function.ToIntFunction;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;

/**
 * Whether a player may cut a block out of a ship's hull. A sealed compartment opened to the sea at depth is lost: Deep
 * Seas' pressure envelope moves inward onto the furniture, which is rated for a few dozen metres, and she implodes within
 * seconds. So a block that walls a sealed compartment on one side and has the sea on the other stays, unless the whole
 * compartment is shallow enough that nothing in the pack could crack there. Plating in the outside of the new room
 * first turns the sea side into ship, and then the cut is free: that is how the sub grows.
 */
final class HullCut {
    /**
     * The weakest rating Deep Seas gives any block of this pack, rope and decals, in metres. Its table is computed from
     * each block's hardness and blast resistance when the server starts; no block comes out below this.
     */
    static final int WEAKEST_RATING_M = 15;
    /** pack/config/create_submarine-server.toml shapeFactorMin: the most a wide flat wall takes off a block's rating. */
    static final double SHAPE_FACTOR_MIN = 0.5;
    /**
     * The deepest a compartment may reach and still be opened: the weakest block, on the weakest shape, still holds here,
     * so the cabin's furniture taking the pressure cracks nothing. Deep Seas cracks a block only below its rating.
     */
    static final int SAFE_DEPTH_M = (int) Math.floor(WEAKEST_RATING_M * SHAPE_FACTOR_MIN);

    /** One of Deep Seas' compartments: its walls, and the cells inside them that hold the air. */
    record Compartment(boolean sealed, Set<BlockPos> hull, Set<BlockPos> internal) {
    }

    enum Cut {
        /** Inside the cabin, between two rooms, or on a hull that holds no sealed air. */
        FREE(false),
        /** Opens a sealed compartment to the sea, but all of it is shallow enough that nothing cracks. */
        SHALLOW(false),
        /** Opens a sealed compartment to the sea deeper than {@link #SAFE_DEPTH_M}. */
        FLOODS(true),
        /** Deep Seas is installed but its compartments cannot be read, so nobody can say what is behind the block. */
        UNREADABLE(true);

        private final boolean refused;

        Cut(boolean refused) {
            this.refused = refused;
        }

        boolean refused() {
            return refused;
        }
    }

    /** What a cut opens and how deep the deepest cell it opens is, in metres under the surface. */
    record Verdict(Cut cut, int depth) {
        static final Verdict UNREADABLE = new Verdict(Cut.UNREADABLE, 0);
    }

    private HullCut() {
    }

    /**
     * Judges cutting {@code cell} out of a ship. {@code withinShip} is Deep Seas' own test for the sea side of a hull
     * block: a cell outside it is open water, while a cell walled in by plating is part of the ship even before it holds air.
     */
    static Verdict judge(BlockPos cell, Predicate<BlockPos> withinShip, List<Compartment> compartments, ToIntFunction<BlockPos> depthOf) {
        if (!seaBeyond(cell, withinShip)) {
            return new Verdict(Cut.FREE, 0);
        }
        boolean walls = false;
        int deepest = Integer.MIN_VALUE;
        for (Compartment compartment : compartments) {
            if (compartment.sealed() && compartment.hull().contains(cell)) {
                walls = true;
                for (BlockPos inside : compartment.internal()) {
                    deepest = Math.max(deepest, depthOf.applyAsInt(inside));
                }
            }
        }
        if (!walls) {
            return new Verdict(Cut.FREE, 0);
        }
        return new Verdict(deepest > SAFE_DEPTH_M ? Cut.FLOODS : Cut.SHALLOW, deepest);
    }

    private static boolean seaBeyond(BlockPos cell, Predicate<BlockPos> withinShip) {
        for (Direction side : Direction.values()) {
            if (!withinShip.test(cell.relative(side))) {
                return true;
            }
        }
        return false;
    }

    /**
     * How deep a plot cell sits, the way Deep Seas measures a hull block: the surface over the ship less the floor of the
     * cell's middle in the world. Deep Seas keeps the surface as the ship's depth, from the rounded height of her pose.
     */
    static int depth(int shipDepth, double poseY, double cellWorldY) {
        return shipDepth + (int) Math.round(poseY) - (int) Math.floor(cellWorldY);
    }
}
