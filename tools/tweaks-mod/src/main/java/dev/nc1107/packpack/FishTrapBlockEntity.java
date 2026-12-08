package dev.nc1107.packpack;

import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.core.HolderLookup;
import net.minecraft.core.NonNullList;
import net.minecraft.nbt.CompoundTag;
import net.minecraft.network.chat.Component;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.tags.FluidTags;
import net.minecraft.world.Container;
import net.minecraft.world.ContainerHelper;
import net.minecraft.world.MenuProvider;
import net.minecraft.world.WorldlyContainer;
import net.minecraft.world.entity.player.Inventory;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.inventory.AbstractContainerMenu;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.level.Level;
import net.minecraft.world.level.block.entity.BlockEntity;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.storage.loot.LootParams;
import net.minecraft.world.level.storage.loot.LootTable;
import net.minecraft.world.level.storage.loot.parameters.LootContextParamSets;
import net.minecraft.world.level.storage.loot.parameters.LootContextParams;
import net.minecraft.world.phys.Vec3;

import java.util.HashMap;
import java.util.Map;

/**
 * Slot 0 is the bait and slots 1 to 8 the catch. A trap makes one attempt per {@link FishTrapRule#ATTEMPT_TICKS}
 * ticks (its own phase, from its position), so between attempts a tick costs one modulo.
 */
public final class FishTrapBlockEntity extends BlockEntity implements WorldlyContainer, MenuProvider {
    private static final int[] ALL_SLOTS = java.util.stream.IntStream.range(0, FishTrapRule.SLOTS).toArray();
    private static final Map<Level, TrapSet> TRAPS = new HashMap<>();
    /** Test only (FishTrapProbe): the ticks between attempts, so an end to end run need not wait minutes. */
    private static volatile int attemptTicksOverride = 0;

    private NonNullList<ItemStack> items = NonNullList.withSize(FishTrapRule.SLOTS, ItemStack.EMPTY);

    public FishTrapBlockEntity(BlockPos pos, BlockState state) {
        super(FishTrap.BLOCK_ENTITY.get(), pos, state);
    }

    static void overrideAttemptTicks(int ticks) {
        attemptTicksOverride = ticks;
    }

    private static int attemptTicks() {
        return attemptTicksOverride > 0 ? attemptTicksOverride : FishTrapRule.ATTEMPT_TICKS;
    }

    static void serverTick(Level level, BlockPos pos, BlockState state, FishTrapBlockEntity trap) {
        if (FishTrapRule.attemptsAt(level.getGameTime(), pos.asLong(), attemptTicks())) {
            trap.attempt((ServerLevel) level, state);
        }
    }

    private void attempt(ServerLevel level, BlockState state) {
        boolean waterAbove = level.getFluidState(worldPosition.above()).is(FluidTags.WATER);
        if (!FishTrapRule.canFish(state.getValue(FishTrapBlock.WATERLOGGED), waterAbove)) {
            return;
        }
        TrapSet traps = TRAPS.get(level);
        int neighbours = traps == null ? 0 : traps.neighbours(worldPosition, FishTrapRule.CROWD_RADIUS);
        boolean baited = FishTrap.isBait(items.get(FishTrapRule.BAIT_SLOT));
        if (!FishTrapRule.catches(FishTrapRule.chance(baited, neighbours), level.random.nextDouble())) {
            return;
        }
        if (store(level, rollCatch(level)) && baited) {
            items.get(FishTrapRule.BAIT_SLOT).shrink(1);
        }
        setChanged();
    }

    private ItemStack rollCatch(ServerLevel level) {
        LootParams params = new LootParams.Builder(level)
                .withParameter(LootContextParams.ORIGIN, Vec3.atCenterOf(worldPosition))
                .create(LootContextParamSets.CHEST);
        LootTable table = level.getServer().reloadableRegistries().getLootTable(FishTrap.CATCH);
        return table.getRandomItems(params).stream().findFirst().orElse(ItemStack.EMPTY);
    }

    /** Puts a catch into the first catch slot that takes it, and says whether it fit: a full trap loses nothing, it just stops. */
    private boolean store(ServerLevel level, ItemStack catchStack) {
        if (catchStack.isEmpty()) {
            return false;
        }
        for (int slot = 1; slot < FishTrapRule.SLOTS && !catchStack.isEmpty(); slot++) {
            ItemStack held = items.get(slot);
            if (held.isEmpty()) {
                items.set(slot, catchStack.split(catchStack.getCount()));
            } else if (ItemStack.isSameItemSameComponents(held, catchStack) && held.getCount() < held.getMaxStackSize()) {
                int moved = Math.min(catchStack.getCount(), held.getMaxStackSize() - held.getCount());
                held.grow(moved);
                catchStack.shrink(moved);
            }
        }
        return catchStack.isEmpty();
    }

    @Override
    public void onLoad() {
        super.onLoad();
        if (level instanceof ServerLevel serverLevel) {
            TRAPS.computeIfAbsent(serverLevel, key -> new TrapSet()).add(worldPosition);
        }
    }

    @Override
    public void setRemoved() {
        super.setRemoved();
        TrapSet traps = level == null ? null : TRAPS.get(level);
        if (traps != null) {
            traps.remove(worldPosition);
            if (traps.isEmpty()) {
                TRAPS.remove(level);
            }
        }
    }

    @Override
    protected void saveAdditional(CompoundTag tag, HolderLookup.Provider registries) {
        super.saveAdditional(tag, registries);
        ContainerHelper.saveAllItems(tag, items, registries);
    }

    @Override
    protected void loadAdditional(CompoundTag tag, HolderLookup.Provider registries) {
        super.loadAdditional(tag, registries);
        items = NonNullList.withSize(FishTrapRule.SLOTS, ItemStack.EMPTY);
        ContainerHelper.loadAllItems(tag, items, registries);
    }

    @Override
    public Component getDisplayName() {
        return Component.translatable("block.packpack_tweaks.fish_trap");
    }

    @Override
    public AbstractContainerMenu createMenu(int id, Inventory inventory, Player player) {
        return new FishTrapMenu(id, inventory, this);
    }

    @Override
    public int getContainerSize() {
        return FishTrapRule.SLOTS;
    }

    @Override
    public boolean isEmpty() {
        return items.stream().allMatch(ItemStack::isEmpty);
    }

    @Override
    public ItemStack getItem(int slot) {
        return items.get(slot);
    }

    @Override
    public ItemStack removeItem(int slot, int amount) {
        ItemStack taken = ContainerHelper.removeItem(items, slot, amount);
        if (!taken.isEmpty()) {
            setChanged();
        }
        return taken;
    }

    @Override
    public ItemStack removeItemNoUpdate(int slot) {
        return ContainerHelper.takeItem(items, slot);
    }

    @Override
    public void setItem(int slot, ItemStack stack) {
        items.set(slot, stack);
        stack.limitSize(getMaxStackSize(stack));
        setChanged();
    }

    @Override
    public boolean stillValid(Player player) {
        return Container.stillValidBlockEntity(this, player);
    }

    @Override
    public void clearContent() {
        items.clear();
    }

    @Override
    public boolean canPlaceItem(int slot, ItemStack stack) {
        return slot == FishTrapRule.BAIT_SLOT && FishTrap.isBait(stack);
    }

    @Override
    public int[] getSlotsForFace(Direction side) {
        return ALL_SLOTS;
    }

    @Override
    public boolean canPlaceItemThroughFace(int slot, ItemStack stack, Direction side) {
        return canPlaceItem(slot, stack);
    }

    @Override
    public boolean canTakeItemThroughFace(int slot, ItemStack stack, Direction side) {
        return slot != FishTrapRule.BAIT_SLOT;
    }
}
