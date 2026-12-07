package dev.nc1107.packpack;

import dev.ryanhcode.sable.api.block.BlockWithSubLevelCollisionCallback;
import dev.ryanhcode.sable.api.physics.callback.BlockSubLevelCollisionCallback;
import net.minecraft.core.Direction;
import net.minecraft.sounds.SoundEvents;
import net.minecraft.tags.FluidTags;
import net.minecraft.world.item.BlockItem;
import net.minecraft.world.item.DoubleHighBlockItem;
import net.minecraft.world.item.Item;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.DoorBlock;
import net.minecraft.world.level.block.SoundType;
import net.minecraft.world.level.block.TransparentBlock;
import net.minecraft.world.level.block.state.BlockBehaviour;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.block.state.properties.BlockSetType;
import net.minecraft.world.level.material.FluidState;
import net.minecraft.world.level.material.PushReaction;
import net.minecraft.world.level.material.MapColor;
import net.neoforged.bus.api.IEventBus;
import net.neoforged.neoforge.registries.DeferredBlock;
import net.neoforged.neoforge.registries.DeferredItem;
import net.neoforged.neoforge.registries.DeferredRegister;

/**
 * The start sub's hull and windows, made by the civilisation that built the domes and rated for the
 * deep by Deep Seas (config/submarine_hull.json). They drop nothing when broken, so the start sub
 * can't be stripped for deep-rated plating: expanding it takes plating found in the cities.
 * Very hard rather than unbreakable, because the sub has to assemble into a Sable ship later.
 */
public final class RelicBlocks {
    private static final DeferredRegister.Blocks BLOCKS = DeferredRegister.createBlocks(PackPackTweaks.MOD_ID);

    /** Obsidian-hard, so breaking it by accident is unlikely and on purpose is slow. */
    private static final float HARDNESS = 50.0f;
    private static final float BLAST_RESISTANCE = 1200.0f;

    public static final DeferredBlock<Block> RELIC_HULL = BLOCKS.register("relic_hull", () -> new HullBlock(
        BlockBehaviour.Properties.of()
            .mapColor(MapColor.COLOR_BLACK)
            .strength(HARDNESS, BLAST_RESISTANCE)
            .requiresCorrectToolForDrops()
            .sound(SoundType.NETHERITE_BLOCK)
            .noLootTable()));

    public static final DeferredBlock<TransparentBlock> RELIC_GLASS = BLOCKS.register("relic_glass", () -> new GlassBlock(
        BlockBehaviour.Properties.of()
            .mapColor(MapColor.COLOR_CYAN)
            .strength(HARDNESS, BLAST_RESISTANCE)
            .sound(SoundType.GLASS)
            .noOcclusion()
            .isValidSpawn((state, level, pos, type) -> false)
            .isRedstoneConductor((state, level, pos) -> false)
            .isSuffocating((state, level, pos) -> false)
            .isViewBlocking((state, level, pos) -> false)
            .noLootTable()));

    /** Opens by hand like a wooden door, sounds like an iron one; the saucer's airlock at depth. */
    public static final BlockSetType RELIC_SET = BlockSetType.register(new BlockSetType("packpack_tweaks_relic", true, false, false,
            BlockSetType.PressurePlateSensitivity.MOBS, SoundType.NETHERITE_BLOCK, SoundEvents.IRON_DOOR_CLOSE, SoundEvents.IRON_DOOR_OPEN,
            SoundEvents.IRON_TRAPDOOR_CLOSE, SoundEvents.IRON_TRAPDOOR_OPEN, SoundEvents.METAL_PRESSURE_PLATE_CLICK_OFF,
            SoundEvents.METAL_PRESSURE_PLATE_CLICK_ON, SoundEvents.STONE_BUTTON_CLICK_OFF, SoundEvents.STONE_BUTTON_CLICK_ON));

    /** Rated for the deep like the hull: a wooden door gives way at about 49 m, cracking the hull it is part of. */
    public static final DeferredBlock<DoorBlock> RELIC_DOOR = BLOCKS.register("relic_door", () -> new DoorPanel(RELIC_SET,
        BlockBehaviour.Properties.of()
            .mapColor(MapColor.COLOR_BLACK)
            .strength(HARDNESS, BLAST_RESISTANCE)
            .requiresCorrectToolForDrops()
            .sound(SoundType.NETHERITE_BLOCK)
            .noOcclusion()
            .pushReaction(PushReaction.DESTROY)
            .noLootTable()));

    public static final DeferredItem<BlockItem> RELIC_HULL_ITEM = PackPackItems.ITEMS.registerSimpleBlockItem(RELIC_HULL, new Item.Properties());
    public static final DeferredItem<BlockItem> RELIC_GLASS_ITEM = PackPackItems.ITEMS.registerSimpleBlockItem(RELIC_GLASS, new Item.Properties());
    public static final DeferredItem<DoubleHighBlockItem> RELIC_DOOR_ITEM = PackPackItems.ITEMS.register("relic_door",
        () -> new DoubleHighBlockItem(RELIC_DOOR.get(), new Item.Properties()));

    private RelicBlocks() {
    }

    public static void register(IEventBus modBus) {
        BLOCKS.register(modBus);
    }

    /** The plating reports its hits to the ship telemetry's contact log (tools/tweaks-mod README). */
    private static final class HullBlock extends Block implements BlockWithSubLevelCollisionCallback {
        HullBlock(Properties properties) {
            super(properties);
        }

        @Override
        public BlockSubLevelCollisionCallback sable$getCallback() {
            return ContactLog.CALLBACK;
        }
    }

    private static final class GlassBlock extends TransparentBlock implements BlockWithSubLevelCollisionCallback {
        GlassBlock(Properties properties) {
            super(properties);
        }

        /**
         * The sea against the glass drew a water face at the sea's own light level, a dark film over the whole window
         * seen from the cabin. Without it the cabin sees through to the underwater fog (UnderSeaFog), as a swimmer
         * does; from the water side there is no face to miss.
         */
        @Override
        public boolean shouldHideAdjacentFluidFace(BlockState state, Direction selfFace, FluidState adjacentFluid) {
            return adjacentFluid.is(FluidTags.WATER) || super.shouldHideAdjacentFluidFace(state, selfFace, adjacentFluid);
        }

        @Override
        public BlockSubLevelCollisionCallback sable$getCallback() {
            return ContactLog.CALLBACK;
        }
    }

    private static final class DoorPanel extends DoorBlock implements BlockWithSubLevelCollisionCallback {
        DoorPanel(BlockSetType type, Properties properties) {
            super(type, properties);
        }

        @Override
        public BlockSubLevelCollisionCallback sable$getCallback() {
            return ContactLog.CALLBACK;
        }
    }
}
