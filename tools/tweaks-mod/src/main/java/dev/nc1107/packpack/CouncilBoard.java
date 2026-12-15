package dev.nc1107.packpack;

import java.util.HashMap;
import java.util.Map;
import java.util.UUID;
import net.minecraft.core.BlockPos;
import net.minecraft.core.HolderLookup;
import net.minecraft.nbt.CompoundTag;
import net.minecraft.nbt.ListTag;
import net.minecraft.nbt.Tag;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.level.saveddata.SavedData;

/**
 * The overworld's record of what each player has paid and sold today at every requisition terminal, by the terminal's
 * position and the player, so it survives a restart ({@link CouncilAllowances}). The requests that are up are not kept:
 * they follow from the terminal and the day, so everyone at a dome sees the same board and each has an allowance of their
 * own on it. {@code shift} is only moved by the test probe.
 * <p>
 * The format before the allowances was one shared ledger per terminal under {@code terminals}. It is not read: it only
 * held the counts of the day it was written on, so a world that has one loads with fresh allowances and writes the new
 * format at its next save.
 */
final class CouncilBoard extends SavedData {
    private static final String DATA = "packpack_council";
    private static final String ALLOWANCES = "allowances";

    private long shift;
    private final CouncilAllowances allowances = new CouncilAllowances();

    static CouncilBoard of(ServerLevel level) {
        return level.getServer().overworld().getDataStorage().computeIfAbsent(new SavedData.Factory<>(CouncilBoard::new, CouncilBoard::load), DATA);
    }

    CouncilAllowances allowances() {
        return allowances;
    }

    long today(ServerLevel level) {
        return CouncilRules.epoch(level.getGameTime(), shift);
    }

    void skipDays(int days) {
        shift += days;
        setDirty();
    }

    /** The player's allowance at the terminal, rolled over to today. */
    CouncilRules.Ledger ledger(ServerLevel level, BlockPos terminal, UUID player) {
        return allowances.of(terminal.asLong(), player, today(level));
    }

    static CouncilBoard load(CompoundTag tag, HolderLookup.Provider registries) {
        CouncilBoard board = new CouncilBoard();
        board.shift = tag.getLong("shift");
        for (Tag raw : tag.getList(ALLOWANCES, Tag.TAG_COMPOUND)) {
            CompoundTag entry = (CompoundTag) raw;
            if (!entry.hasUUID("player")) {
                continue;
            }
            Map<Integer, Integer> filled = new HashMap<>();
            int[] counts = entry.getIntArray("filled");
            for (int slot = 0; slot < counts.length; slot++) {
                if (counts[slot] > 0) {
                    filled.put(slot, counts[slot]);
                }
            }
            Map<String, Integer> bought = new HashMap<>();
            CompoundTag sold = entry.getCompound("bought");
            for (String key : sold.getAllKeys()) {
                bought.put(key, sold.getInt(key));
            }
            CouncilRules.Ledger ledger = new CouncilRules.Ledger();
            ledger.restore(entry.getLong("epoch"), filled, bought);
            board.allowances.put(new CouncilAllowances.Key(entry.getLong("pos"), entry.getUUID("player")), ledger);
        }
        return board;
    }

    @Override
    public CompoundTag save(CompoundTag tag, HolderLookup.Provider registries) {
        tag.putLong("shift", shift);
        ListTag entries = new ListTag();
        allowances.kept().forEach((key, ledger) -> {
            CompoundTag entry = new CompoundTag();
            entry.putLong("pos", key.terminal());
            entry.putUUID("player", key.player());
            entry.putLong("epoch", ledger.epoch);
            Map<Integer, Integer> filled = ledger.filledCounts();
            int[] counts = new int[filled.keySet().stream().mapToInt(Integer::intValue).max().orElse(-1) + 1];
            filled.forEach((slot, count) -> counts[slot] = count);
            entry.putIntArray("filled", counts);
            CompoundTag bought = new CompoundTag();
            ledger.bought.forEach(bought::putInt);
            entry.put("bought", bought);
            entries.add(entry);
        });
        tag.put(ALLOWANCES, entries);
        return tag;
    }
}
