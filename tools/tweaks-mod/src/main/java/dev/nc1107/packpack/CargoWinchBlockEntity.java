package dev.nc1107.packpack;

import dev.ryanhcode.sable.companion.math.Pose3dc;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.sounds.SoundEvents;
import net.minecraft.sounds.SoundSource;
import net.minecraft.world.entity.item.ItemEntity;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.level.block.entity.BlockEntity;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.phys.AABB;
import net.minecraft.world.phys.Vec3;
import net.neoforged.neoforge.capabilities.Capabilities;
import net.neoforged.neoforge.items.IItemHandler;
import net.neoforged.neoforge.items.ItemHandlerHelper;

import javax.annotation.Nullable;
import java.util.ArrayList;
import java.util.List;

/**
 * Reels loose items from the winch's zone into the containers beside it. An item is only ever moved by what the
 * container took of it: the entity keeps whatever did not fit, so a full hold, a moving ship, an unloaded chunk or a
 * stopping server cannot lose or double a stack. Only loose item entities are reeled: no container, grave or
 * inventory is ever read from, and an item that is set aside for a player (it has a target) is left where it is.
 */
public final class CargoWinchBlockEntity extends BlockEntity {
    public CargoWinchBlockEntity(BlockPos pos, BlockState state) {
        super(CargoWinch.BLOCK_ENTITY.get(), pos, state);
    }

    void serverTick(ServerLevel level) {
        tick(level, level.getGameTime());
    }

    void tick(ServerLevel level, long gameTime) {
        if (!WinchRule.due(gameTime, worldPosition.asLong()) || !getBlockState().getValue(CargoWinch.WinchBlock.ON)) {
            return;
        }
        List<IItemHandler> holds = holds(level);
        if (holds.isEmpty()) {
            return;
        }
        Direction facing = getBlockState().getValue(CargoWinch.WinchBlock.FACING);
        Pose3dc pose = shipPose();
        Vec3 centre = Vec3.atCenterOf(worldPosition);
        int reeled = 0;
        for (ItemEntity item : level.getEntitiesOfClass(ItemEntity.class, worldBox(facing, centre, pose), item -> reelable(item, facing, centre, pose))) {
            if (reeled >= WinchRule.STACKS_PER_PULSE) {
                break;
            }
            if (reel(item, holds)) {
                reeled++;
            }
        }
        if (reeled > 0) {
            Vec3 at = worldOf(centre, pose);
            level.playSound(null, at.x, at.y, at.z, SoundEvents.CHAIN_STEP, SoundSource.BLOCKS, 0.5f, 1.0f);
        }
    }

    @Nullable
    private Pose3dc shipPose() {
        var ship = ShipParts.shipOf(this);
        return ship == null ? null : ship.logicalPose();
    }

    private static Vec3 worldOf(Vec3 local, @Nullable Pose3dc pose) {
        return pose == null ? local : pose.transformPosition(local);
    }

    /** The zone's corners in the world, boxed: the ship may be turned, so the exact test is made on each item in its own axes. */
    private static AABB worldBox(Direction facing, Vec3 centre, @Nullable Pose3dc pose) {
        double side = WinchRule.RADIUS;
        Vec3 a = centre.add(corner(facing, WinchRule.NEAR, -side, -side));
        Vec3 b = centre.add(corner(facing, WinchRule.FAR, side, side));
        if (pose == null) {
            return new AABB(a, b).inflate(0.5);
        }
        AABB box = null;
        for (int i = 0; i < 8; i++) {
            Vec3 c = centre.add(corner(facing, (i & 1) == 0 ? WinchRule.NEAR : WinchRule.FAR, (i & 2) == 0 ? -side : side, (i & 4) == 0 ? -side : side));
            Vec3 w = pose.transformPosition(c);
            AABB point = new AABB(w, w);
            box = box == null ? point : box.minmax(point);
        }
        return box.inflate(0.5);
    }

    /** An offset {@code along} the facing and {@code u}, {@code v} across it, in the winch's own axes. */
    private static Vec3 corner(Direction facing, double along, double u, double v) {
        return switch (facing.getAxis()) {
            case X -> new Vec3(along * facing.getStepX(), u, v);
            case Y -> new Vec3(u, along * facing.getStepY(), v);
            case Z -> new Vec3(u, v, along * facing.getStepZ());
        };
    }

    private static boolean reelable(ItemEntity item, Direction facing, Vec3 centre, @Nullable Pose3dc pose) {
        if (!item.isAlive() || item.getItem().isEmpty() || item.getTarget() != null) {
            return false;
        }
        Vec3 local = pose == null ? item.position() : pose.transformPositionInverse(item.position());
        return WinchRule.inZone(facing, local.x - centre.x, local.y - centre.y, local.z - centre.z);
    }

    private List<IItemHandler> holds(ServerLevel level) {
        Direction facing = getBlockState().getValue(CargoWinch.WinchBlock.FACING);
        List<IItemHandler> holds = new ArrayList<>();
        for (Direction side : Direction.values()) {
            if (side == facing) {
                continue;
            }
            IItemHandler hold = level.getCapability(Capabilities.ItemHandler.BLOCK, worldPosition.relative(side), side.getOpposite());
            if (hold != null) {
                holds.add(hold);
            }
        }
        return holds;
    }

    /** Moves what the holds take of the item's stack; the entity keeps the rest, or goes when nothing is left. */
    private static boolean reel(ItemEntity item, List<IItemHandler> holds) {
        ItemStack stack = item.getItem();
        ItemStack rest = stack.copy();
        for (IItemHandler hold : holds) {
            rest = ItemHandlerHelper.insertItemStacked(hold, rest, false);
            if (rest.isEmpty()) {
                break;
            }
        }
        if (rest.getCount() == stack.getCount()) {
            return false;
        }
        if (rest.isEmpty()) {
            item.discard();
        } else {
            item.setItem(rest);
        }
        return true;
    }
}
