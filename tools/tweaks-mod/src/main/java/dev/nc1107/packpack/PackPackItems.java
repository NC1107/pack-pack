package dev.nc1107.packpack;

import net.minecraft.world.item.Item;
import net.neoforged.neoforge.registries.DeferredItem;
import net.neoforged.neoforge.registries.DeferredRegister;

/** The one item registry of the mod, so the creative tab can hold everything it registers. */
final class PackPackItems {
    static final DeferredRegister.Items ITEMS = DeferredRegister.createItems(PackPackTweaks.MOD_ID);

    static final DeferredItem<Item> PP_COIN = ITEMS.register("pp_coin", PpCoin::new);

    /** Sold only at a dome's requisition terminal, so it exists nowhere before the first dome (a test holds the loot tables to that). */
    static final DeferredItem<Item> COUNCIL_PLATE = ITEMS.register("council_plate", () -> new Item(new Item.Properties()));

    /** Found only in the chests of wrecks (tools/salvage.py): never crafted, sold or fished up. */
    static final DeferredItem<Item> BLACK_BOX = ITEMS.register("black_box", BlackBox::new);

    static final DeferredItem<Item> FISH_OIL = ITEMS.register("fish_oil", FishOil::new);

    private PackPackItems() {
    }
}
