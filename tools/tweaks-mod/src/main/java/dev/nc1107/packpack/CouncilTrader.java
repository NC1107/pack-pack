package dev.nc1107.packpack;

import java.util.IdentityHashMap;
import java.util.Map;
import java.util.Optional;
import net.minecraft.core.BlockPos;
import net.minecraft.core.GlobalPos;
import net.minecraft.core.component.DataComponentType;
import net.minecraft.core.component.DataComponents;
import net.minecraft.core.registries.BuiltInRegistries;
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
 * day's requests come first, each paying coins for the goods handed in, then the wares coins buy. A trade counts
 * against the ledger as it is taken, so two players at one terminal draw on one board.
 */
final class CouncilTrader implements Merchant {
    private static final ResourceLocation BACKTANK_AIR = ResourceLocation.parse("create:banktank_air");
    private static final int FULL_BACKTANK_AIR = WorldLayers.BACKTANK_AIR;

    private final ServerLevel level;
    private final BlockPos pos;
    private final MerchantOffers offers = new MerchantOffers();
    private final Map<MerchantOffer, Runnable> counted = new IdentityHashMap<>();
    @Nullable
    private Player customer;

    CouncilTrader(ServerLevel level, BlockPos pos) {
        this.level = level;
        this.pos = pos;
        stock();
    }

    static void open(Player player, ServerLevel level, BlockPos pos) {
        CouncilTrader trader = new CouncilTrader(level, pos);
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
        for (CouncilRules.Ware ware : CouncilRules.WARES) {
            ItemStack goods = goods(ware);
            if (!goods.isEmpty()) {
                add(new ItemCost(item(CouncilRules.COIN), ware.price()), goods, ledger.bought(ware.key()), ware.limit(),
                        () -> ledger.bought.merge(ware.key(), 1, Integer::sum));
            }
        }
    }

    private void add(ItemCost cost, ItemStack result, int uses, int maxUses, Runnable count) {
        MerchantOffer offer = new MerchantOffer(cost, result, maxUses, 0, 0.0f);
        for (int i = 0; i < uses; i++) {
            offer.increaseUses();
        }
        offers.add(offer);
        counted.put(offer, count);
    }

    private ItemStack goods(CouncilRules.Ware ware) {
        ItemStack goods = stack(ware.item(), ware.count());
        switch (ware.kind()) {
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
            case PLAIN -> {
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
