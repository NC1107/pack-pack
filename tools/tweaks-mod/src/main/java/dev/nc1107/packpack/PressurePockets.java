package dev.nc1107.packpack;

import dev.ryanhcode.sable.Sable;
import java.lang.reflect.Method;
import java.util.HashMap;
import java.util.Map;
import java.util.Optional;
import net.minecraft.core.BlockPos;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.network.chat.Component;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.tags.BlockTags;
import net.minecraft.tags.FluidTags;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.Blocks;
import net.minecraft.world.level.block.state.BlockState;
import net.neoforged.bus.api.SubscribeEvent;
import net.neoforged.neoforge.event.tick.PlayerTickEvent;

/**
 * Applies {@link PressureRule} to the players who breathe air in the open sea: once a second, and only for a player
 * whose eyes are out of the water, so a swimmer costs one fluid lookup. Subs that Sable carries, the start sub before
 * it launches (and the pod beside it) are other hulls' business, and so is any pocket that touches a dome's glass or
 * airlock, tower and tube included, whatever they are built from. A room past the rule's cap is judged by the walls
 * nearest the player.
 */
public final class PressurePockets {

    private static final int EVERY_TICKS = 20;
    /** The start sub's pod stays a place to wake up in; its door is wood. */
    private static final int POD_RADIUS = 5;

    private PressurePockets() {
    }

    @SubscribeEvent
    public static void onPlayerTick(PlayerTickEvent.Post event) {
        if (!(event.getEntity() instanceof ServerPlayer player) || player.tickCount % EVERY_TICKS != 0
                || player.isSpectator() || player.isCreative() || player.isEyeInFluid(FluidTags.WATER)
                || !(player.level() instanceof ServerLevel level)) {
            return;
        }
        Integer sea = OuterSea.level(level);
        if (sea == null || player.getEyeY() >= sea || Sable.HELPER.getTrackingSubLevel(player) != null) {
            return;
        }
        BlockPos eye = BlockPos.containing(player.getEyePosition());
        if (isStartSub(level, eye)) {
            return;
        }
        PressureRule.Verdict verdict = PressureRule.check(new LevelCells(level), eye, sea, PressureRule.POCKET_CAP);
        if (verdict.flood()) {
            giveWay(level, player, verdict);
        }
    }

    static void giveWay(ServerLevel level, ServerPlayer player, PressureRule.Verdict verdict) {
        Component first = null;
        for (BlockPos pos : verdict.breaks()) {
            BlockState state = level.getBlockState(pos);
            if (first == null) {
                first = state.getBlock().getName();
            }
            level.destroyBlock(pos, !isNatural(state));
        }
        for (BlockPos cell : verdict.pocket()) {
            if (!level.getBlockState(cell).isAir()) {
                level.destroyBlock(cell, true);
            }
            level.setBlock(cell, Blocks.WATER.defaultBlockState(), 3);
        }
        if (first == null) {
            first = Blocks.SAND.getName();
        }
        player.displayClientMessage(Component.translatable("message.packpack_tweaks.pressure.gives_way", first), true);
    }

    private static boolean isNatural(BlockState state) {
        return state.is(BlockTags.SAND) || state.is(BlockTags.DIRT) || state.is(Blocks.GRAVEL);
    }

    private static boolean isStartSub(ServerLevel level, BlockPos pos) {
        Start start = StartStorage.current(level.getServer());
        BlockPos origin = StartStorage.origin(level);
        if (start.launchBox().offset(origin).contains(pos)) {
            return true;
        }
        BlockPos pod = start.pod().offset(origin);
        return Math.abs(pos.getX() - pod.getX()) <= POD_RADIUS && Math.abs(pos.getY() - pod.getY()) <= POD_RADIUS
                && Math.abs(pos.getZ() - pod.getZ()) <= POD_RADIUS;
    }

    /** The world as the rule reads it. */
    static final class LevelCells implements PressureRule.Cells {
        private final ServerLevel level;

        LevelCells(ServerLevel level) {
            this.level = level;
        }

        @Override
        public boolean dry(BlockPos pos) {
            BlockState state = level.getBlockState(pos);
            return state.getFluidState().isEmpty() && !state.isCollisionShapeFullBlock(level, pos);
        }

        @Override
        public boolean air(BlockPos pos) {
            return level.getBlockState(pos).isAir();
        }

        @Override
        public boolean water(BlockPos pos) {
            return level.getFluidState(pos).is(FluidTags.WATER);
        }

        @Override
        public boolean dome(BlockPos pos) {
            BlockState state = level.getBlockState(pos);
            return state.is(DomeAirlock.GLASS.get()) || state.is(DomeAirlock.DOOR.get());
        }

        @Override
        public int rating(BlockPos pos) {
            return Ratings.of(level.getBlockState(pos));
        }
    }

    /** Deep Seas' hull strength lookup, read by reflection like the rest of the helm's view of it. */
    static final class Ratings {
        private static final String CONFIG = "com.maxenonyme.createsubmarine.submarine.config.HullStrengthConfig";
        private static final Map<Block, Integer> cache = new HashMap<>();
        private static Method lookup;
        private static Method depth;
        private static boolean unavailable;

        private Ratings() {
        }

        static int of(BlockState state) {
            return cache.computeIfAbsent(state.getBlock(), block -> read(block.defaultBlockState()));
        }

        /** Unrated blocks are weak, and so is everything when Deep Seas cannot be asked, except our own plating. */
        private static int read(BlockState state) {
            try {
                if (!unavailable && lookup == null) {
                    Class<?> config = Class.forName(CONFIG);
                    lookup = config.getMethod("getFor", BlockState.class);
                    depth = Class.forName(CONFIG + "$HullProperty").getMethod("maxWaterDepth");
                }
                if (lookup != null) {
                    Optional<?> property = (Optional<?>) lookup.invoke(null, state);
                    if (property.isPresent()) {
                        return (Integer) depth.invoke(property.get());
                    }
                    return 0;
                }
            } catch (ReflectiveOperationException | RuntimeException | LinkageError e) {
                unavailable = true;
            }
            boolean ours = BuiltInRegistries.BLOCK.getKey(state.getBlock()).getNamespace().equals(PackPackTweaks.MOD_ID);
            return ours ? DeepSeas.DEFAULT_HULL_LIMIT : 0;
        }
    }
}
