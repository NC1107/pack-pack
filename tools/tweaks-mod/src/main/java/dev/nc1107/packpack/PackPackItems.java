package dev.nc1107.packpack;

import net.neoforged.neoforge.registries.DeferredRegister;

/** The one item registry of the mod, so the creative tab can hold everything it registers. */
final class PackPackItems {
    static final DeferredRegister.Items ITEMS = DeferredRegister.createItems(PackPackTweaks.MOD_ID);

    private PackPackItems() {
    }
}
