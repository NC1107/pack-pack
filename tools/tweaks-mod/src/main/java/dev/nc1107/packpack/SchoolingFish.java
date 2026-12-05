package dev.nc1107.packpack;

import net.minecraft.core.BlockPos;
import net.minecraft.core.registries.Registries;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.tags.TagKey;
import net.minecraft.world.entity.EntityType;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.level.Level;
import net.minecraft.world.level.LevelAccessor;

/** The fish that live in schools: cod, salmon, tropical fish and Hybrid Aquatic's schooling species. */
public final class SchoolingFish {

    public static final TagKey<EntityType<?>> TAG =
            TagKey.create(Registries.ENTITY_TYPE, ResourceLocation.fromNamespaceAndPath("packpack", "schooling_fish"));

    /** How much bigger than the mods' own a school gets; the biome spawn counts are scaled by the same factor. */
    public static final int SCHOOL_SIZE_FACTOR = 4;

    /** Schools are only worth spawning where a player can see them, so this far up and down from the nearest one. */
    public static final int SPAWN_HEIGHT_AROUND_PLAYER = 24;

    private static final double PLAYER_SEARCH_RADIUS = 128.0;

    private SchoolingFish() {
    }

    public static int biggerSchool(int size) {
        return size * SCHOOL_SIZE_FACTOR;
    }

    /** Whether the water at pos is part of the column around a player, where a school is seen. */
    public static boolean inTheColumnAroundAPlayer(LevelAccessor level, BlockPos pos) {
        if (!(level instanceof Level world)) {
            return false;
        }
        Player player = world.getNearestPlayer(pos.getX(), pos.getY(), pos.getZ(), PLAYER_SEARCH_RADIUS, false);
        return player != null && Math.abs(player.getY() - pos.getY()) <= SPAWN_HEIGHT_AROUND_PLAYER;
    }
}
