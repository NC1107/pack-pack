package dev.nc1107.packpack;

import net.minecraft.world.item.Item;
import net.neoforged.neoforge.registries.DeferredItem;
import net.neoforged.neoforge.registries.DeferredRegister;

/** The one item registry of the mod, so the creative tab can hold everything it registers. */
final class PackPackItems {
    static final DeferredRegister.Items ITEMS = DeferredRegister.createItems(PackPackTweaks.MOD_ID);

    static final DeferredItem<Item> COUNCIL_SCRIP = ITEMS.register("council_scrip", CouncilScrip::new);

    private PackPackItems() {
    }
}
