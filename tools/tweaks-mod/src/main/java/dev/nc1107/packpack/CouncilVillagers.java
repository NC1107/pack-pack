package dev.nc1107.packpack;

import java.util.ArrayList;
import java.util.List;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.world.entity.npc.VillagerTrades;
import net.minecraft.world.item.trading.ItemCost;
import net.minecraft.world.item.trading.MerchantOffer;
import net.neoforged.bus.api.EventPriority;
import net.neoforged.bus.api.SubscribeEvent;
import net.neoforged.fml.common.EventBusSubscriber;
import net.neoforged.neoforge.event.village.VillagerTradesEvent;

/**
 * The villagers of the domes trade in the Council's coins. Their land trades ask for emeralds, which the sea does not
 * have, so every profession's trades are replaced by {@link CouncilRules#VILLAGER_TRADES} (or the generic ones).
 */
@EventBusSubscriber(modid = PackPackTweaks.MOD_ID)
public final class CouncilVillagers {
    private static final int VANILLA_LEVELS = 5;

    private CouncilVillagers() {
    }

    /**
     * Last, so the mods that add trades of their own find the map as vanilla builds it: Hybrid Aquatic indexes a level
     * without checking it, and which of us ran first changed from one boot to the next.
     */
    @SubscribeEvent(priority = EventPriority.LOWEST)
    public static void onTrades(VillagerTradesEvent event) {
        String profession = BuiltInRegistries.VILLAGER_PROFESSION.getKey(event.getType()).getPath();
        List<List<CouncilRules.Trade>> levels = CouncilRules.VILLAGER_TRADES.getOrDefault(profession, CouncilRules.OTHER_TRADES);
        if (profession.equals("none") || profession.equals("nitwit")) {
            return;
        }
        event.getTrades().clear();
        for (int level = 0; level < levels.size(); level++) {
            List<VillagerTrades.ItemListing> listings = new ArrayList<>();
            for (CouncilRules.Trade trade : levels.get(level)) {
                listings.add((trader, random) -> new MerchantOffer(
                        new ItemCost(CouncilTrader.item(trade.give()), trade.giveCount()),
                        CouncilTrader.stack(trade.get(), trade.getCount()), trade.maxUses(), trade.xp(), 0.05f));
            }
            event.getTrades().put(level + 1, listings);
        }
        for (int level = levels.size() + 1; level <= VANILLA_LEVELS; level++) {
            event.getTrades().put(level, new ArrayList<>());
        }
    }
}
