package dev.nc1107.packpack;

import java.util.List;
import net.minecraft.ChatFormatting;
import net.minecraft.core.registries.Registries;
import net.minecraft.network.chat.Component;
import net.minecraft.network.chat.MutableComponent;
import net.minecraft.resources.ResourceKey;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.sounds.SoundEvents;
import net.minecraft.sounds.SoundSource;
import net.minecraft.world.InteractionHand;
import net.minecraft.world.InteractionResultHolder;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.TooltipFlag;
import net.minecraft.world.level.Level;
import net.minecraft.world.level.storage.loot.LootParams;
import net.minecraft.world.level.storage.loot.LootTable;
import net.minecraft.world.level.storage.loot.parameters.LootContextParamSets;
import net.minecraft.world.level.storage.loot.parameters.LootContextParams;
import net.neoforged.neoforge.registries.DeferredItem;

/**
 * What the Council's fabricator hands over that is an item to use: the sonar module, which fits the helm readout of
 * whoever uses it for good, and the supply bags, which open into a roll of their tier's loot table
 * ({@code data/packpack_tweaks/loot_table/bags}) and only for a player who has proven the tier.
 */
final class CouncilGoods {
    static final String SONAR_FLAG = "packpack_sonar";

    static final DeferredItem<Item> SONAR_MODULE = PackPackItems.ITEMS.register("sonar_module", SonarModule::new);
    static final DeferredItem<Item> BAG_STEAM = PackPackItems.ITEMS.register("supply_bag_steam", () -> new SupplyBag("steam", CouncilRules.STEAM));
    static final DeferredItem<Item> BAG_LV = PackPackItems.ITEMS.register("supply_bag_lv", () -> new SupplyBag("lv", CouncilRules.LV));
    static final DeferredItem<Item> BAG_MV = PackPackItems.ITEMS.register("supply_bag_mv", () -> new SupplyBag("mv", CouncilRules.MV));

    private CouncilGoods() {
    }

    /** Loads the class, which registers the items, while the mod is constructed. */
    static void init() {
    }

    /** The tiers the e2e harness's fake angler has "proven": a fake player's advancements are not tracked, so the probe records them here. */
    static final java.util.Set<String> FAKE_PROOFS = java.util.concurrent.ConcurrentHashMap.newKeySet();

    /** Whether a player has proven a tier by holding its machinery once, which is the advancement of that name. */
    static boolean proven(ServerPlayer player, String advancement) {
        return player instanceof net.neoforged.neoforge.common.util.FakePlayer ? FAKE_PROOFS.contains(advancement) : Chapter1.reached(player, advancement);
    }

    static boolean hasSonar(Player player) {
        return PlayerPersisted.of(player).getBoolean(SONAR_FLAG);
    }

    /** What a bag's table gives out for a player, as the bag does when opened. */
    static List<ItemStack> roll(ServerLevel level, ServerPlayer player, String tier) {
        ResourceKey<LootTable> key = ResourceKey.create(Registries.LOOT_TABLE, ResourceLocation.fromNamespaceAndPath(PackPackTweaks.MOD_ID, "bags/" + tier));
        LootParams params = new LootParams.Builder(level)
                .withParameter(LootContextParams.ORIGIN, player.position())
                .withParameter(LootContextParams.THIS_ENTITY, player)
                .create(LootContextParamSets.GIFT);
        return level.getServer().reloadableRegistries().getLootTable(key).getRandomItems(params);
    }

    private static final class SonarModule extends Item {
        SonarModule() {
            super(new Item.Properties().stacksTo(16));
        }

        @Override
        public InteractionResultHolder<ItemStack> use(Level level, Player player, InteractionHand hand) {
            ItemStack stack = player.getItemInHand(hand);
            if (level.isClientSide) {
                return InteractionResultHolder.sidedSuccess(stack, true);
            }
            if (hasSonar(player)) {
                player.displayClientMessage(Component.translatable("message.packpack_tweaks.sonar.have"), true);
                return InteractionResultHolder.fail(stack);
            }
            PlayerPersisted.of(player).putBoolean(SONAR_FLAG, true);
            stack.shrink(1);
            level.playSound(null, player.blockPosition(), SoundEvents.BEACON_POWER_SELECT, SoundSource.PLAYERS, 1.0f, 1.4f);
            player.displayClientMessage(Component.translatable("message.packpack_tweaks.sonar.fitted"), false);
            return InteractionResultHolder.sidedSuccess(stack, false);
        }

        @Override
        public void appendHoverText(ItemStack stack, TooltipContext context, List<Component> lines, TooltipFlag flag) {
            lines.add(Component.translatable("item.packpack_tweaks.sonar_module.tooltip").withStyle(ChatFormatting.GRAY));
        }
    }

    private static final class SupplyBag extends Item {
        private final String tier;
        private final String proof;

        SupplyBag(String tier, String proof) {
            super(new Item.Properties());
            this.tier = tier;
            this.proof = proof;
        }

        @Override
        public InteractionResultHolder<ItemStack> use(Level level, Player player, InteractionHand hand) {
            ItemStack stack = player.getItemInHand(hand);
            if (!(level instanceof ServerLevel server) || !(player instanceof ServerPlayer who)) {
                return InteractionResultHolder.sidedSuccess(stack, level.isClientSide);
            }
            if (!proven(who, proof)) {
                player.displayClientMessage(Component.translatable("message.packpack_tweaks.bag.locked"), true);
                return InteractionResultHolder.fail(stack);
            }
            MutableComponent listing = Component.empty();
            for (ItemStack given : roll(server, who, tier)) {
                if (!listing.getSiblings().isEmpty()) {
                    listing.append(", ");
                }
                listing.append(given.getCount() + " ").append(given.getHoverName());
                player.getInventory().placeItemBackInInventory(given);
            }
            stack.shrink(1);
            level.playSound(null, player.blockPosition(), SoundEvents.BUNDLE_DROP_CONTENTS, SoundSource.PLAYERS, 1.0f, 1.0f);
            player.displayClientMessage(Component.translatable("message.packpack_tweaks.bag.opened", listing), false);
            return InteractionResultHolder.sidedSuccess(stack, false);
        }

        @Override
        public void appendHoverText(ItemStack stack, TooltipContext context, List<Component> lines, TooltipFlag flag) {
            lines.add(Component.translatable("item.packpack_tweaks.supply_bag.tooltip").withStyle(ChatFormatting.GRAY));
        }
    }
}
