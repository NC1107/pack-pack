package dev.nc1107.packpack;

import net.minecraft.core.BlockPos;
import net.minecraft.core.registries.Registries;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.tags.TagKey;
import net.minecraft.util.Mth;
import net.minecraft.world.entity.Mob;
import net.minecraft.world.phys.Vec3;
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

    /**
     * The most Boids may change a schooling fish's velocity in one tick. Against a cruising speed of 0.2 to 0.3 that
     * turns a fish about 10 degrees a tick at most.
     */
    public static final double MAX_STEERING = 0.04;

    /** How far a schooling fish's yaw and pitch may turn in one tick: half a turn takes it most of a second. */
    public static final float MAX_TURN_DEGREES = 12f;

    /** Below this horizontal speed the velocity's heading is mostly noise, and a fish keeps its yaw. */
    private static final double MIN_TURNING_SPEED = 0.02;

    public static int biggerSchool(int size) {
        return size * SCHOOL_SIZE_FACTOR;
    }

    public static Vec3 capSteering(Vec3 steering) {
        double length = steering.length();
        return length > MAX_STEERING ? steering.scale(MAX_STEERING / length) : steering;
    }

    public static void turnTowards(Mob fish, Vec3 velocity) {
        double horizontal = velocity.horizontalDistance();
        float yaw = fish.getYRot();
        if (horizontal >= MIN_TURNING_SPEED) {
            float targetYaw = (float) (Mth.atan2(velocity.z, velocity.x) * Mth.RAD_TO_DEG) - 90f;
            yaw = Mth.approachDegrees(yaw, targetYaw, MAX_TURN_DEGREES);
        }
        float targetPitch = (float) -(Mth.atan2(velocity.y, horizontal) * Mth.RAD_TO_DEG);
        float pitch = Mth.approach(fish.getXRot(), targetPitch, MAX_TURN_DEGREES);
        fish.setYRot(Mth.wrapDegrees(yaw));
        fish.setXRot(pitch);
        fish.setYHeadRot(fish.getYRot());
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
