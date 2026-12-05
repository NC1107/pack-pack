package dev.nc1107.packpack;

import net.minecraft.ChatFormatting;
import net.minecraft.core.registries.Registries;
import net.minecraft.network.chat.Component;
import net.minecraft.resources.ResourceKey;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.tags.ItemTags;
import net.minecraft.tags.TagKey;
import net.minecraft.world.inventory.MenuType;
import net.minecraft.world.item.BlockItem;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.TooltipFlag;
import net.minecraft.world.level.block.SoundType;
import net.minecraft.world.level.block.entity.BlockEntityType;
import net.minecraft.world.level.block.state.BlockBehaviour;
import net.minecraft.world.level.material.MapColor;
import net.minecraft.world.level.material.PushReaction;
import net.minecraft.world.level.storage.loot.LootTable;
import net.neoforged.bus.api.IEventBus;
import net.neoforged.neoforge.capabilities.Capabilities;
import net.neoforged.neoforge.capabilities.RegisterCapabilitiesEvent;
import net.neoforged.neoforge.common.extensions.IMenuTypeExtension;
import net.neoforged.neoforge.items.wrapper.InvWrapper;
import net.neoforged.neoforge.items.wrapper.SidedInvWrapper;
import net.neoforged.neoforge.registries.DeferredBlock;
import net.neoforged.neoforge.registries.DeferredHolder;
import net.neoforged.neoforge.registries.DeferredItem;
import net.neoforged.neoforge.registries.DeferredRegister;

import java.util.List;

/**
 * The fish trap: the passive food source for a diver who cannot swim. A waterlogged basket that catches fish while it
 * stands in water (rules in {@link FishTrapRule}, the catch in {@link FishTrapBlockEntity}), holds a bait slot and
 * eight slots of catch, and opens like a chest. Hoppers and pipes take the catch out and put bait in.
 */
public final class FishTrap {
    private static final DeferredRegister.Blocks BLOCKS = DeferredRegister.createBlocks(PackPackTweaks.MOD_ID);
    private static final DeferredRegister.Items ITEMS = DeferredRegister.createItems(PackPackTweaks.MOD_ID);
    private static final DeferredRegister<BlockEntityType<?>> BLOCK_ENTITIES =
            DeferredRegister.create(Registries.BLOCK_ENTITY_TYPE, PackPackTweaks.MOD_ID);
    private static final DeferredRegister<MenuType<?>> MENUS = DeferredRegister.create(Registries.MENU, PackPackTweaks.MOD_ID);

    /** Kelp and dried kelp: the bait is used up one at a time, each time it brings a fish in. */
    static final TagKey<Item> BAIT = ItemTags.create(ResourceLocation.fromNamespaceAndPath(PackPackTweaks.MOD_ID, "fish_trap_bait"));
    static final ResourceKey<LootTable> CATCH = ResourceKey.create(Registries.LOOT_TABLE,
            ResourceLocation.fromNamespaceAndPath(PackPackTweaks.MOD_ID, "gameplay/fish_trap"));

    public static final DeferredBlock<FishTrapBlock> BLOCK = BLOCKS.register("fish_trap", () -> new FishTrapBlock(
            BlockBehaviour.Properties.of()
                    .mapColor(MapColor.COLOR_BROWN)
                    .strength(0.8f)
                    .sound(SoundType.BAMBOO_WOOD)
                    .noOcclusion()
                    .pushReaction(PushReaction.DESTROY)));

    public static final DeferredItem<BlockItem> ITEM = ITEMS.register("fish_trap", () -> new BlockItem(BLOCK.get(), new Item.Properties()) {
        @Override
        public void appendHoverText(ItemStack stack, TooltipContext context, List<Component> lines, TooltipFlag flag) {
            lines.add(Component.translatable("block.packpack_tweaks.fish_trap.tooltip").withStyle(ChatFormatting.GRAY));
        }
    });

    public static final DeferredHolder<BlockEntityType<?>, BlockEntityType<FishTrapBlockEntity>> BLOCK_ENTITY =
            BLOCK_ENTITIES.register("fish_trap", () -> BlockEntityType.Builder.of(FishTrapBlockEntity::new, BLOCK.get()).build(null));

    public static final DeferredHolder<MenuType<?>, MenuType<FishTrapMenu>> MENU = MENUS.register("fish_trap",
            () -> IMenuTypeExtension.create((id, inventory, buffer) -> FishTrapMenu.client(id, inventory)));

    private FishTrap() {
    }

    public static void register(IEventBus modBus) {
        BLOCKS.register(modBus);
        ITEMS.register(modBus);
        BLOCK_ENTITIES.register(modBus);
        MENUS.register(modBus);
        modBus.addListener(FishTrap::exposeInventory);
    }

    static boolean isBait(ItemStack stack) {
        return stack.is(BAIT);
    }

    private static void exposeInventory(RegisterCapabilitiesEvent event) {
        event.registerBlockEntity(Capabilities.ItemHandler.BLOCK, BLOCK_ENTITY.get(),
                (trap, side) -> side == null ? new InvWrapper(trap) : new SidedInvWrapper(trap, side));
    }
}
