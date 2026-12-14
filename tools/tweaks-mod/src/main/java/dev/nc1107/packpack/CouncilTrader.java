package dev.nc1107.packpack;

import com.simibubi.create.content.equipment.armor.BacktankUtil;
import java.util.HashSet;
import java.util.IdentityHashMap;
import java.util.Map;
import java.util.Optional;
import java.util.Set;
import net.minecraft.core.BlockPos;
import net.minecraft.core.GlobalPos;
import net.minecraft.core.component.DataComponentType;
import net.minecraft.core.component.DataComponents;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.core.registries.Registries;
import net.minecraft.resources.ResourceKey;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.item.enchantment.Enchantment;
import net.minecraft.network.chat.Component;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.sounds.SoundEvent;
import net.minecraft.sounds.SoundEvents;
import net.minecraft.sounds.SoundSource;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.component.LodestoneTracker;
import net.minecraft.world.item.trading.ItemCost;
import net.minecraft.world.item.trading.Merchant;
import net.minecraft.world.item.trading.MerchantOffer;
import net.minecraft.world.item.trading.MerchantOffers;
import net.minecraft.world.level.Level;
import org.jetbrains.annotations.Nullable;

/**
 * The trading screen of a requisition terminal: the vanilla merchant screen, filled from the terminal's ledger. The
 * day's requests come first, each paying coins for the goods handed in, then the wares coins buy, some with a GregTech
 * part as the second payment. A ware the viewer has not proven the tier of, or the keel kit while the viewer's sub is
 * not lost, is listed used up, so the list keeps its places and the viewer can see what is coming. A trade counts
 * against the ledger as it is taken, so two players at one terminal draw on one board.
 */
final class CouncilTrader implements Merchant {
    private static final ResourceLocation BACKTANK_AIR = ResourceLocation.parse("create:banktank_air");
    private static final int COIN_SLOT_MAX = 64;
    private static final int FULL_BACKTANK_AIR = WorldLayers.BACKTANK_AIR;
    private static final ResourceKey<Enchantment> CAPACITY = ResourceKey.create(Registries.ENCHANTMENT, ResourceLocation.parse("create:capacity"));

    private final ServerLevel level;
    private final BlockPos pos;
    private final MerchantOffers offers = new MerchantOffers();
    private final Map<MerchantOffer, Runnable> counted = new IdentityHashMap<>();
    private final Set<String> proven = new HashSet<>();
    @Nullable
    private Player customer;

    CouncilTrader(ServerLevel level, BlockPos pos, @Nullable Player viewer) {
        this.level = level;
        this.pos = pos;
        if (viewer instanceof ServerPlayer player) {
            for (String proof : CouncilRules.PROOFS) {
                if (CouncilGoods.proven(player, proof)) {
                    proven.add(proof);
                }
            }
        }
        stock();
    }

    static void open(Player player, ServerLevel level, BlockPos pos) {
        CouncilTrader trader = new CouncilTrader(level, pos, player);
        trader.setTradingPlayer(player);
        trader.openTradingScreen(player, Component.translatable("block.packpack_tweaks.council_terminal"), 1);
    }

    MerchantOffers offers() {
        return offers;
    }

    private void stock() {
        CouncilBoard board = CouncilBoard.of(level);
        CouncilRules.Ledger ledger = board.ledger(level, pos);
        var requests = CouncilRules.board(pos.asLong(), ledger.epoch);
        for (int slot = 0; slot < requests.size(); slot++) {
            CouncilRules.Request request = requests.get(slot);
            ItemStack coins = stack(CouncilRules.COIN, request.coins());
            int index = slot;
            add(new ItemCost(item(request.item()), request.count()), coins, ledger.filled[slot], CouncilRules.FILLS, () -> ledger.filled[index]++);
        }
        boolean lost = CouncilRules.WARES.stream().anyMatch(w -> w.kind() == CouncilRules.Kind.KEEL && CouncilRules.open(w, proven)) && Keel.lost(level);
        Optional<BlockPos> keelSite = lost ? Keel.site(level, pos) : Optional.empty();
        for (CouncilRules.Ware ware : CouncilRules.WARES) {
            ItemStack goods = goods(ware, keelSite);
            if (!goods.isEmpty()) {
                boolean open = CouncilRules.open(ware, proven) && (ware.kind() != CouncilRules.Kind.KEEL || keelSite.isPresent());
                int uses = open ? ledger.bought(ware.key()) : ware.limit();
                Optional<ItemCost> part = Optional.ofNullable(ware.part()).map(p -> new ItemCost(item(p.item()), p.count()));
                int slotCoins = Math.min(ware.price(), COIN_SLOT_MAX);
                add(new ItemCost(item(CouncilRules.COIN), slotCoins), part, goods, uses, ware.limit(), ware.price() - slotCoins, () -> {
                    ledger.bought.merge(ware.key(), 1, Integer::sum);
                    if (ware.kind() == CouncilRules.Kind.KEEL) {
                        layKeel();
                    }
                });
            }
        }
    }

    private void add(ItemCost cost, ItemStack result, int uses, int maxUses, Runnable count) {
        add(cost, Optional.empty(), result, uses, maxUses, 0, count);
    }

    /**
     * A pay slot holds one stack, and the merchant menu caps what an offer asks of it there, so a price above a stack of
     * coins is a stack in the slot and the rest taken from the buyer's pockets when the trade goes through.
     */
    private final class Priced extends MerchantOffer {
        private final int surcharge;

        Priced(ItemCost cost, Optional<ItemCost> second, ItemStack result, int maxUses, int surcharge) {
            super(cost, second, result, 0, maxUses, 0, 0.0f);
            this.surcharge = surcharge;
        }

        @Override
        public boolean satisfiedBy(ItemStack first, ItemStack second) {
            if (!super.satisfiedBy(first, second) || surcharge == 0) {
                return super.satisfiedBy(first, second);
            }
            int carried = customer == null ? 0 : customer.getInventory().countItem(item(CouncilRules.COIN));
            if (carried >= surcharge) {
                return true;
            }
            if (customer instanceof ServerPlayer player) {
                player.displayClientMessage(Component.translatable("message.packpack_tweaks.council.more_coins", getBaseCostA().getCount() + surcharge, surcharge - carried), true);
            }
            return false;
        }

        void collect() {
            int owed = surcharge;
            var inventory = customer.getInventory();
            for (int slot = 0; slot < inventory.getContainerSize() && owed > 0; slot++) {
                ItemStack held = inventory.getItem(slot);
                if (held.is(item(CouncilRules.COIN))) {
                    int taken = Math.min(owed, held.getCount());
                    held.shrink(taken);
                    owed -= taken;
                }
            }
        }
    }

    private void add(ItemCost cost, Optional<ItemCost> second, ItemStack result, int uses, int maxUses, int surcharge, Runnable count) {
        MerchantOffer offer = new Priced(cost, second, result, maxUses, surcharge);
        for (int i = 0; i < uses; i++) {
            offer.increaseUses();
        }
        offers.add(offer);
        counted.put(offer, count);
    }

    /** The new keel goes down when the kit is paid for: the player is told where, and what the register says of the old sub. */
    private void layKeel() {
        Optional<BlockPos> site = Keel.site(level, pos);
        boolean laid = site.isPresent() && Keel.lay(level, site.get());
        if (customer == null) {
            return;
        }
        if (laid) {
            BlockPos at = site.get();
            customer.displayClientMessage(Component.translatable("message.packpack_tweaks.keel.laid",
                    Math.round(Math.hypot(at.getX() - pos.getX(), at.getZ() - pos.getZ())), String.format("%03d", Compass.bearing(at.getX() - pos.getX(), at.getZ() - pos.getZ()))), false);
        } else {
            CouncilRules.WARES.stream().filter(w -> w.kind() == CouncilRules.Kind.KEEL).findFirst().ifPresent(w -> {
                customer.getInventory().placeItemBackInInventory(stack(CouncilRules.COIN, w.price()));
                customer.getInventory().placeItemBackInInventory(stack(w.part().item(), w.part().count()));
            });
            customer.displayClientMessage(Component.translatable("message.packpack_tweaks.keel.failed"), false);
        }
    }

    private ItemStack goods(CouncilRules.Ware ware, Optional<BlockPos> keelSite) {
        ItemStack goods = stack(ware.item(), ware.count());
        switch (ware.kind()) {
            case DEEP_TANK_I, DEEP_TANK_II -> {
                @SuppressWarnings("unchecked")
                DataComponentType<Integer> air = (DataComponentType<Integer>) BuiltInRegistries.DATA_COMPONENT_TYPE.get(BACKTANK_AIR);
                var capacity = level.registryAccess().lookupOrThrow(Registries.ENCHANTMENT).get(CAPACITY);
                if (air == null || capacity.isEmpty()) {
                    return ItemStack.EMPTY;
                }
                goods.enchant(capacity.get(), ware.kind() == CouncilRules.Kind.DEEP_TANK_I ? 1 : 2);
                goods.set(air, BacktankUtil.maxAir(goods));
            }
            case KEEL -> {
                Optional<BlockPos> site = keelSite;
                BlockPos at = site.orElse(pos);
                goods.set(DataComponents.LODESTONE_TRACKER, new LodestoneTracker(Optional.of(GlobalPos.of(Level.OVERWORLD, at.above(Keel.SPAWN_ABOVE))), false));
                goods.set(DataComponents.ITEM_NAME, Component.translatable("item.packpack_tweaks.keel_bearing"));
            }
            case BAG_STEAM, BAG_LV, BAG_MV -> {
            }
            case FULL_BACKTANK -> {
                @SuppressWarnings("unchecked")
                DataComponentType<Integer> air = (DataComponentType<Integer>) BuiltInRegistries.DATA_COMPONENT_TYPE.get(BACKTANK_AIR);
                if (air == null) {
                    return ItemStack.EMPTY;
                }
                goods.set(air, FULL_BACKTANK_AIR);
            }
            case VENT_CHART -> {
                Optional<VentLayout.Site> site = VentLayout.nearest(pos.getX(), pos.getZ());
                if (site.isEmpty()) {
                    return ItemStack.EMPTY;
                }
                BlockPos field = new BlockPos(site.get().x(), VentLayout.coreY(), site.get().z());
                goods.set(DataComponents.LODESTONE_TRACKER, new LodestoneTracker(Optional.of(GlobalPos.of(Level.OVERWORLD, field)), false));
                goods.set(DataComponents.ITEM_NAME, Component.translatable("item.packpack_tweaks.vent_chart"));
            }
            case PLAIN, SONAR -> {
            }
        }
        return goods;
    }

    static net.minecraft.world.item.Item item(String id) {
        return BuiltInRegistries.ITEM.get(ResourceLocation.parse(id));
    }

    static ItemStack stack(String id, int count) {
        return new ItemStack(item(id), count);
    }

    @Override
    public void setTradingPlayer(@Nullable Player player) {
        customer = player;
    }

    @Nullable
    @Override
    public Player getTradingPlayer() {
        return customer;
    }

    @Override
    public MerchantOffers getOffers() {
        return offers;
    }

    @Override
    public void overrideOffers(MerchantOffers replacement) {
    }

    @Override
    public void notifyTrade(MerchantOffer offer) {
        offer.increaseUses();
        if (offer instanceof Priced priced && customer != null) {
            priced.collect();
        }
        Runnable count = counted.get(offer);
        if (count != null) {
            count.run();
            CouncilBoard.of(level).setDirty();
            level.playSound(null, pos, getNotifyTradeSound(), SoundSource.BLOCKS, 1.0f, 1.0f);
        }
    }

    @Override
    public void notifyTradeUpdated(ItemStack stack) {
    }

    @Override
    public int getVillagerXp() {
        return 0;
    }

    @Override
    public void overrideXp(int xp) {
    }

    @Override
    public boolean showProgressBar() {
        return false;
    }

    @Override
    public SoundEvent getNotifyTradeSound() {
        return SoundEvents.VILLAGER_YES;
    }

    @Override
    public boolean isClientSide() {
        return level.isClientSide;
    }
}
