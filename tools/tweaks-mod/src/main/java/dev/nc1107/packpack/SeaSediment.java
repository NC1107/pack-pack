package dev.nc1107.packpack;

import java.util.List;
import net.minecraft.network.chat.Component;
import net.minecraft.util.ColorRGBA;
import net.minecraft.world.item.BlockItem;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.TooltipFlag;
import net.minecraft.world.level.block.Block;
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
 * <p>
 * Rich sea sediment is the same block found in patches near wrecks and ruins ({@link SedimentPatches}), and it
 * washes for more metal. It can't be crafted: the dredge stays the renewable source.
 */
public final class SeaSediment {
    private static final DeferredRegister.Blocks BLOCKS = DeferredRegister.createBlocks(PackPackTweaks.MOD_ID);

    /** The dust a falling sediment block leaves, the grey-brown of the texture. */
    private static final ColorRGBA DUST = new ColorRGBA(0x8a8170);

    public static final DeferredBlock<ColoredFallingBlock> BLOCK = BLOCKS.register("sea_sediment", () -> new ColoredFallingBlock(DUST,
            BlockBehaviour.Properties.of()
                    .mapColor(MapColor.COLOR_GRAY)
                    .strength(0.6f)
                    .sound(SoundType.GRAVEL)));

    public static final DeferredItem<BlockItem> ITEM = PackPackItems.ITEMS.registerSimpleBlockItem(BLOCK, new Item.Properties());

    public static final DeferredBlock<ColoredFallingBlock> RICH_BLOCK = BLOCKS.register("rich_sea_sediment", () -> new ColoredFallingBlock(DUST,
            BlockBehaviour.Properties.ofFullCopy(BLOCK.get())));

    public static final DeferredItem<BlockItem> RICH_ITEM = PackPackItems.ITEMS.registerItem("rich_sea_sediment",
            properties -> new RichSedimentItem(RICH_BLOCK.get(), properties));

    /** Says what the block is for, so a player who finds a patch knows to take it to the fan. */
    private static final class RichSedimentItem extends BlockItem {
        RichSedimentItem(Block block, Properties properties) {
            super(block, properties);
        }

        @Override
        public void appendHoverText(ItemStack stack, TooltipContext context, List<Component> tooltip, TooltipFlag flag) {
            tooltip.add(Component.translatable("block.packpack_tweaks.rich_sea_sediment.tooltip"));
        }
    }

    private SeaSediment() {
    }

    public static void register(IEventBus modBus) {
        BLOCKS.register(modBus);
    }
}
