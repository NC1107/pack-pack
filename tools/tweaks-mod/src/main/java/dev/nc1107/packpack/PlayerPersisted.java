package dev.nc1107.packpack;

import net.minecraft.nbt.CompoundTag;
import net.minecraft.nbt.Tag;
import net.minecraft.world.entity.player.Player;

/**
 * The one part of a player's persistent data that death does not clear: NeoForge copies only this nested
 * compound to the new player, and everything stored at the root is lost with the old one.
 */
final class PlayerPersisted {
    private PlayerPersisted() {
    }

    static CompoundTag of(Player player) {
        CompoundTag root = player.getPersistentData();
        if (!root.contains(Player.PERSISTED_NBT_TAG, Tag.TAG_COMPOUND)) {
            root.put(Player.PERSISTED_NBT_TAG, new CompoundTag());
        }
        return root.getCompound(Player.PERSISTED_NBT_TAG);
    }
}
