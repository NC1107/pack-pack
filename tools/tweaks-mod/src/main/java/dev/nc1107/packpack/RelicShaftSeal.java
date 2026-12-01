package dev.nc1107.packpack;

import com.simibubi.create.content.kinetics.base.AbstractEncasedShaftBlock;
import com.simibubi.create.content.kinetics.simpleRelays.SimpleKineticBlockEntity;
import com.simibubi.create.foundation.block.IBE;
import net.minecraft.core.registries.Registries;
import net.minecraft.world.item.BlockItem;
import net.minecraft.world.item.Item;
import net.minecraft.world.level.block.SoundType;
import net.minecraft.world.level.block.entity.BlockEntityType;
import net.minecraft.world.level.block.state.BlockBehaviour;
import net.minecraft.world.level.material.MapColor;
import net.neoforged.bus.api.IEventBus;
import net.neoforged.neoforge.registries.DeferredBlock;
import net.neoforged.neoforge.registries.DeferredHolder;
import net.neoforged.neoforge.registries.DeferredItem;
import net.neoforged.neoforge.registries.DeferredRegister;

/**
 * Where the drive shaft leaves the start sub's hull: a full block of relic plating that carries
 * rotation straight through like an encased shaft, so the hull stays closed around the shaft and
 * Deep Seas rates it as hull (config/submarine_hull.json). Unlike the plating it drops itself, so
 * a player who rebuilds the drive line can take it back out.
 */
public final class RelicShaftSeal {
    private static final DeferredRegister.Blocks BLOCKS = DeferredRegister.createBlocks(PackPackTweaks.MOD_ID);
    private static final DeferredRegister.Items ITEMS = DeferredRegister.createItems(PackPackTweaks.MOD_ID);
    private static final DeferredRegister<BlockEntityType<?>> BLOCK_ENTITIES =
            DeferredRegister.create(Registries.BLOCK_ENTITY_TYPE, PackPackTweaks.MOD_ID);

    public static final DeferredBlock<SealBlock> BLOCK = BLOCKS.register("relic_shaft_seal", () -> new SealBlock(
            BlockBehaviour.Properties.of()
                    .mapColor(MapColor.COLOR_BLACK)
                    .strength(5.0f, 1200.0f)
                    .requiresCorrectToolForDrops()
                    .sound(SoundType.NETHERITE_BLOCK)));

    public static final DeferredItem<BlockItem> ITEM = ITEMS.registerSimpleBlockItem(BLOCK, new Item.Properties());

    @SuppressWarnings("DataFlowIssue")
    public static final DeferredHolder<BlockEntityType<?>, BlockEntityType<SimpleKineticBlockEntity>> BLOCK_ENTITY =
            BLOCK_ENTITIES.register("relic_shaft_seal", () -> BlockEntityType.Builder.of(
                    (pos, state) -> new SimpleKineticBlockEntity(RelicShaftSeal.BLOCK_ENTITY.get(), pos, state), BLOCK.get()).build(null));

    private RelicShaftSeal() {
    }

    public static void register(IEventBus modBus) {
        BLOCKS.register(modBus);
        ITEMS.register(modBus);
        BLOCK_ENTITIES.register(modBus);
    }

    public static final class SealBlock extends AbstractEncasedShaftBlock implements IBE<SimpleKineticBlockEntity> {
        SealBlock(Properties properties) {
            super(properties);
        }

        @Override
        public Class<SimpleKineticBlockEntity> getBlockEntityClass() {
            return SimpleKineticBlockEntity.class;
        }

        @Override
        public BlockEntityType<? extends SimpleKineticBlockEntity> getBlockEntityType() {
            return BLOCK_ENTITY.get();
        }
    }
}
