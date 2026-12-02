package dev.nc1107.packpack;

import net.minecraft.core.BlockPos;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.level.LevelReader;

/** The council keycard. It only differs from a plain item in that sneaking does not stop it working on an airlock. */
public final class Keycard extends Item {
    Keycard(Properties properties) {
        super(properties);
    }

    /** Vanilla skips a block's use for a sneaking player holding anything, and the airlock is a block use. */
    @Override
    public boolean doesSneakBypassUse(ItemStack stack, LevelReader level, BlockPos pos, Player player) {
        return level.getBlockState(pos).is(DomeAirlock.DOOR.get());
    }
}
