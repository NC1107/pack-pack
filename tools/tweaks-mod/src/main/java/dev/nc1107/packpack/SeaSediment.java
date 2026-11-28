package dev.nc1107.packpack;

import net.minecraft.util.ColorRGBA;
import net.minecraft.world.item.BlockItem;
import net.minecraft.world.item.Item;
import net.minecraft.world.level.block.ColoredFallingBlock;
import net.minecraft.world.level.block.SoundType;
import net.minecraft.world.level.block.state.BlockBehaviour;
import net.minecraft.world.level.material.MapColor;
import net.neoforged.bus.api.IEventBus;
import net.neoforged.neoforge.registries.DeferredBlock;
import net.neoforged.neoforge.registries.DeferredItem;
import net.neoforged.neoforge.registries.DeferredRegister;

/**
 * Sand and gravel packed together from the sea floor. There is no stone down here, so sediment is
 * where it starts: it smelts into stone, and washing it under a fan (pack/kubejs) gives the first
 * iron, copper and zinc before GregTech. It falls like the gravel it's made of.
 */
public final class SeaSediment {
    private static final DeferredRegister.Blocks BLOCKS = DeferredRegister.createBlocks(PackPackTweaks.MOD_ID);
    private static final DeferredRegister.Items ITEMS = DeferredRegister.createItems(PackPackTweaks.MOD_ID);

    /** The dust a falling sediment block leaves, the grey-brown of the texture. */
    private static final ColorRGBA DUST = new ColorRGBA(0x8a8170);

    public static final DeferredBlock<ColoredFallingBlock> BLOCK = BLOCKS.register("sea_sediment", () -> new ColoredFallingBlock(DUST,
            BlockBehaviour.Properties.of()
                    .mapColor(MapColor.COLOR_GRAY)
                    .strength(0.6f)
                    .sound(SoundType.GRAVEL)));

    public static final DeferredItem<BlockItem> ITEM = ITEMS.registerSimpleBlockItem(BLOCK, new Item.Properties());

    private SeaSediment() {
    }

    public static void register(IEventBus modBus) {
        BLOCKS.register(modBus);
        ITEMS.register(modBus);
    }
}
