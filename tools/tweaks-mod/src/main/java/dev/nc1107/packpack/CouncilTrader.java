package dev.nc1107.packpack;

import com.simibubi.create.content.equipment.armor.BacktankUtil;
import java.util.HashSet;
import java.util.IdentityHashMap;
import java.util.Map;
import java.util.Optional;
import java.util.Set;
import java.util.UUID;
import java.util.function.BooleanSupplier;
import net.minecraft.core.BlockPos;
import net.minecraft.core.GlobalPos;
import net.minecraft.core.component.DataComponentType;
import net.minecraft.core.component.DataComponents;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.core.registries.Registries;
import net.minecraft.resources.ResourceKey;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.SimpleMenuProvider;
import net.minecraft.world.entity.player.Inventory;
import net.minecraft.world.inventory.ClickType;
import net.minecraft.world.inventory.MerchantContainer;
import net.minecraft.world.inventory.MerchantMenu;
import net.minecraft.world.inventory.Slot;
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
 * not lost, is listed used up, so the list keeps its places and the viewer can see what is coming. The requests up are
 * the dome's and the same for everyone, but a trade counts against the viewer's own allowance at this terminal, so the
 * players of a dome do not use each other's fills and limits up. The offers are a copy of the allowance made when the
 * screen opened, so every offer asks the live one again at the moment of the trade ({@link Menu}), before anything is
 * paid. Only the keel kit is the world's: it is sold while the one sub is lost, and a laid keel ends that for all.
 */
final class CouncilTrader implements Merchant {
    private static final ResourceLocation BACKTANK_AIR = ResourceLocation.parse("create:banktank_air");
    private static final int FULL_BACKTANK_AIR = WorldLayers.BACKTANK_AIR;
    private static final ResourceKey<Enchantment> CAPACITY = ResourceKey.create(Registries.ENCHANTMENT, ResourceLocation.parse("create:capacity"));

    private final ServerLevel level;
    private final BlockPos pos;
    private final UUID player;
    private final MerchantOffers offers = new MerchantOffers();
    private final Map<MerchantOffer, Runnable> counted = new IdentityHashMap<>();
    private final Set<String> proven = new HashSet<>();
    @Nullable
    private Player customer;
    private long stockedEpoch;

    CouncilTrader(ServerLevel level, BlockPos pos, Player viewer) {
        this.level = level;
        this.pos = pos;
        this.player = viewer.getUUID();
        if (viewer instanceof ServerPlayer server) {
            for (String proof : CouncilRules.PROOFS) {
                if (CouncilGoods.proven(server, proof)) {
                    proven.add(proof);
                }
            }
        }
        stock();
    }

    static void open(Player player, ServerLevel level, BlockPos pos) {
        CouncilTrader trader = new CouncilTrader(level, pos, player);
        trader.setTradingPlayer(player);
        var id = player.openMenu(new SimpleMenuProvider((window, inventory, viewer) -> trader.menu(window, inventory), title(pos)));
        if (id.isPresent()) {
            describeDome(player, pos);
            player.sendMerchantOffers(id.getAsInt(), trader.offers, 1, trader.getVillagerXp(), trader.showProgressBar(), trader.canRestock());
        }
    }

    /** The dome's name and what it is known for, over the trades. */
    static Component title(BlockPos pos) {
        return Component.translatable("container.packpack_tweaks.council_terminal", CouncilSpecialties.nameAt(pos.asLong()), CouncilSpecialties.at(pos.asLong()).name());
    }

    /** What the dome sells and wants that others do not, and the way to the domes round it, so a player can plan the next trip. */
    private static void describeDome(Player player, BlockPos pos) {
        CouncilSpecialties.Specialty specialty = CouncilSpecialties.at(pos.asLong());
        player.displayClientMessage(Component.translatable("message.packpack_tweaks.council.dome", CouncilSpecialties.nameAt(pos.asLong()), specialty.name(), specialty.sells(),
                item(specialty.wanted().item()).getDescription()), false);
        for (CouncilSpecialties.Neighbour near : CouncilSpecialties.neighbours(pos.asLong())) {
            player.displayClientMessage(Component.translatable("message.packpack_tweaks.council.near", near.name(), near.specialty().name(),
                    String.format("%03d", near.bearing()), near.distance(), near.specialty().sells()), false);
        }
    }

    MerchantMenu menu(int window, Inventory inventory) {
        return new Menu(window, inventory, this);
    }

    /**
     * The merchant menu with the goods in the result slot checked against the live ledger before they can be taken: the
     * result of a stale screen is already in the slot, and the vanilla menu pays only after the goods have changed hands.
     */
    private static final class Menu extends MerchantMenu {
        private final CouncilTrader trader;

        Menu(int window, Inventory inventory, CouncilTrader trader) {
            super(window, inventory, trader);
            this.trader = trader;
        }

        @Override
        public void clicked(int slotId, int button, ClickType type, Player player) {
            if (slotId == RESULT_SLOT && !stillSold(player)) {
                return;
            }
            super.clicked(slotId, button, type, player);
        }

        @Override
        public ItemStack quickMoveStack(Player player, int index) {
            if (index == RESULT_SLOT && !stillSold(player)) {
                return ItemStack.EMPTY;
            }
            return super.quickMoveStack(player, index);
        }

        private boolean stillSold(Player player) {
            Slot result = getSlot(RESULT_SLOT);
            if (!result.hasItem() || !(((MerchantContainer) result.container).getActiveOffer() instanceof Priced priced) || priced.allowed()) {
                return true;
            }
            trader.restock();
            result.set(ItemStack.EMPTY);
            slotsChanged(result.container);
            if (player instanceof ServerPlayer viewer) {
                viewer.displayClientMessage(Component.translatable("message.packpack_tweaks.council.gone"), true);
                viewer.sendMerchantOffers(containerId, trader.offers, 1, 0, false, trader.canRestock());
            }
            return false;
        }
    }

    /** The offers made again from the live ledger, for a screen that found out it was out of date. */
    private void restock() {
        offers.clear();
        counted.clear();
        stock();
    }

    /** The ledger as it stands now, or null if the day has turned since the screen was stocked: its board is another one. */
    @Nullable
    private CouncilRules.Ledger live() {
        CouncilRules.Ledger ledger = CouncilBoard.of(level).ledger(level, pos, player);
        return ledger.epoch == stockedEpoch ? ledger : null;
    }

    MerchantOffers offers() {
        return offers;
    }

    private void stock() {
        CouncilBoard board = CouncilBoard.of(level);
        CouncilRules.Ledger ledger = board.ledger(level, pos, player);
        stockedEpoch = ledger.epoch;
        var requests = CouncilRules.requests(pos.asLong(), ledger.epoch);
        for (int slot = 0; slot < requests.size(); slot++) {
            CouncilRules.Request request = requests.get(slot);
            ItemStack coins = stack(CouncilRules.COIN, request.coins());
            int index = slot;
            add(new ItemCost(item(request.item()), request.count()), coins, ledger.filled(slot), CouncilRules.FILLS, () -> {
                CouncilRules.Ledger now = live();
                return now != null && now.canFill(index);
            }, () -> {
                CouncilRules.Ledger now = live();
                if (now != null) {
                    now.fill(index);
                }
            });
        }
        boolean lost = CouncilRules.waresAt(pos.asLong()).stream().anyMatch(w -> w.kind() == CouncilRules.Kind.KEEL && CouncilRules.open(w, proven)) && Keel.lost(level);
        BooleanSupplier keelOpen = () -> Keel.lost(level) && Keel.site(level, pos).isPresent();
        Optional<BlockPos> keelSite = lost ? Keel.site(level, pos) : Optional.empty();
        for (CouncilRules.Ware ware : CouncilRules.waresAt(pos.asLong())) {
            ItemStack goods = goods(ware, keelSite);
            if (!goods.isEmpty()) {
                boolean open = CouncilRules.open(ware, proven) && (ware.kind() != CouncilRules.Kind.KEEL || keelSite.isPresent());
                int uses = open ? ledger.bought(ware.key()) : ware.limit();
                Optional<ItemCost> part = Optional.ofNullable(ware.part()).map(p -> new ItemCost(item(p.item()), p.count()));
                int slotCoins = CouncilRules.slotCoins(ware.price());
                BooleanSupplier stillOpen = () -> {
                    CouncilRules.Ledger now = live();
                    return now != null && CouncilRules.open(ware, proven) && now.canBuy(ware) && (ware.kind() != CouncilRules.Kind.KEEL || keelOpen.getAsBoolean());
                };
                add(new ItemCost(item(CouncilRules.COIN), slotCoins), part, goods, uses, ware.limit(), CouncilRules.surcharge(ware.price()), stillOpen, () -> {
                    CouncilRules.Ledger now = live();
                    if (now != null) {
                        now.buy(ware.key());
                    }
                    if (ware.kind() == CouncilRules.Kind.KEEL) {
                        layKeel();
                    }
                });
            }
        }
        stockBuybacks(ledger);
    }

    private void stockBuybacks(CouncilRules.Ledger ledger) {
        for (CouncilRules.Buyback buyback : CouncilRules.BUYBACKS) {
            String key = buyback.ledgerKey();
            add(new ItemCost(item(buyback.item()), buyback.count()), stack(CouncilRules.COIN, buyback.coins()), ledger.bought(key), buyback.limit(), () -> {
                CouncilRules.Ledger now = live();
                return now != null && now.canBuy(key, buyback.limit());
            }, () -> {
                CouncilRules.Ledger now = live();
                if (now != null) {
                    now.buy(key);
                }
            });
        }
    }

    private void add(ItemCost cost, ItemStack result, int uses, int maxUses, BooleanSupplier allowed, Runnable count) {
        add(cost, Optional.empty(), result, uses, maxUses, 0, allowed, count);
    }

    /**
     * A pay slot holds one stack, and the merchant menu caps what an offer asks of it there, so a price above a stack of
     * coins is a stack in the slot and the rest taken from the buyer's pockets when the trade goes through. The rest is
     * also sent to the client as the offer's special price difference, which the vanilla price clamps to a stack, and
     * {@code MerchantScreenMixin} adds it back to the coins drawn in the row.
     */
    private final class Priced extends MerchantOffer {
        private final int surcharge;
        private final BooleanSupplier allowed;

        Priced(ItemCost cost, Optional<ItemCost> second, ItemStack result, int maxUses, int surcharge, BooleanSupplier allowed) {
            super(cost, second, result, 0, maxUses, 0, 0.0f);
            this.surcharge = surcharge;
            this.allowed = allowed;
            setSpecialPriceDiff(surcharge);
        }

        /** Whether the live ledger still has this offer to give. */
        boolean allowed() {
            return allowed.getAsBoolean();
        }

        @Override
        public boolean satisfiedBy(ItemStack first, ItemStack second) {
            if (!super.satisfiedBy(first, second) || !allowed.getAsBoolean()) {
                return false;
            }
            if (surcharge == 0) {
                return true;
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

    private void add(ItemCost cost, Optional<ItemCost> second, ItemStack result, int uses, int maxUses, int surcharge, BooleanSupplier allowed, Runnable count) {
        MerchantOffer offer = new Priced(cost, second, result, maxUses, surcharge, allowed);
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
