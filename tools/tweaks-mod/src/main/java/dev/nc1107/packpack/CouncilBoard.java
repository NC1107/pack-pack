package dev.nc1107.packpack;

import java.util.HashMap;
import java.util.Map;
import net.minecraft.core.BlockPos;
import net.minecraft.core.HolderLookup;
import net.minecraft.nbt.CompoundTag;
import net.minecraft.nbt.ListTag;
import net.minecraft.nbt.Tag;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.level.saveddata.SavedData;

/**
 * The overworld's record of what every requisition terminal has paid and sold today, by the terminal's position, so a
 * dome's board is shared by everyone in it and survives a restart. {@code shift} is only moved by the test probe.
 */
final class CouncilBoard extends SavedData {
    private static final String DATA = "packpack_council";

    private long shift;
    private final Map<Long, CouncilRules.Ledger> ledgers = new HashMap<>();

    static CouncilBoard of(ServerLevel level) {
        return level.getServer().overworld().getDataStorage().computeIfAbsent(new SavedData.Factory<>(CouncilBoard::new, CouncilBoard::load), DATA);
    }

    long today(ServerLevel level) {
        return CouncilRules.epoch(level.getGameTime(), shift);
    }

    void skipDays(int days) {
        shift += days;
        setDirty();
    }

    /** The terminal's ledger, rolled over to today. */
    CouncilRules.Ledger ledger(ServerLevel level, BlockPos pos) {
        CouncilRules.Ledger ledger = ledgers.computeIfAbsent(pos.asLong(), key -> new CouncilRules.Ledger());
        ledger.roll(today(level));
        return ledger;
    }

    static CouncilBoard load(CompoundTag tag, HolderLookup.Provider registries) {
        CouncilBoard board = new CouncilBoard();
        board.shift = tag.getLong("shift");
        for (Tag raw : tag.getList("terminals", Tag.TAG_COMPOUND)) {
            CompoundTag entry = (CompoundTag) raw;
            CouncilRules.Ledger ledger = new CouncilRules.Ledger();
            ledger.epoch = entry.getLong("epoch");
            int[] filled = entry.getIntArray("filled");
            System.arraycopy(filled, 0, ledger.filled, 0, Math.min(filled.length, ledger.filled.length));
            CompoundTag bought = entry.getCompound("bought");
            for (String key : bought.getAllKeys()) {
                ledger.bought.put(key, bought.getInt(key));
            }
            board.ledgers.put(entry.getLong("pos"), ledger);
        }
        return board;
    }

    @Override
    public CompoundTag save(CompoundTag tag, HolderLookup.Provider registries) {
        tag.putLong("shift", shift);
        ListTag terminals = new ListTag();
        ledgers.forEach((pos, ledger) -> {
            CompoundTag entry = new CompoundTag();
            entry.putLong("pos", pos);
            entry.putLong("epoch", ledger.epoch);
            entry.putIntArray("filled", ledger.filled);
            CompoundTag bought = new CompoundTag();
            ledger.bought.forEach(bought::putInt);
            entry.put("bought", bought);
            terminals.add(entry);
        });
        tag.put("terminals", terminals);
        return tag;
    }
}
