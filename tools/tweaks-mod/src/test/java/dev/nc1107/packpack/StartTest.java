package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.util.HashSet;
import java.util.Optional;
import net.minecraft.core.BlockPos;
import net.minecraft.nbt.CompoundTag;
import org.junit.jupiter.api.Test;

class StartTest {

    private static CompoundTag full() {
        CompoundTag tag = new CompoundTag();
        tag.putInt("version", 1);
        tag.putIntArray("launch_box", new int[]{-12, -4, -6, 14, 9, 10});
        tag.putIntArray("cabin", new int[]{-8, 4, -3, 12, 8, 3});
        tag.putIntArray("cradle", new int[]{-8, 5, 0});
        tag.putIntArray("screw", new int[]{-11, 5, 0});
        tag.putIntArray("pod", new int[]{-16, -3, 0});
        tag.putIntArray("first_airlock", new int[]{575, -12, 127});
        return tag;
    }

    @Test
    void parsesEveryField() {
        Start start = Start.parse(full()).orElseThrow();
        assertEquals(new Start.IntBox(-12, -4, -6, 14, 9, 10), start.launchBox());
        assertEquals(Optional.of(new Start.IntBox(-8, 4, -3, 12, 8, 3)), start.cabin());
        assertEquals(Optional.of(new BlockPos(-8, 5, 0)), start.cradle());
        assertEquals(Optional.of(new BlockPos(-11, 5, 0)), start.screw());
        assertEquals(new BlockPos(-16, -3, 0), start.pod());
        assertEquals(new BlockPos(575, -12, 127), start.firstAirlock());
    }

    @Test
    void aWorldWithoutTheStorageHasNothingToParse() {
        CompoundTag old = new CompoundTag();
        old.putInt("y", -10);
        old.putByte("built", (byte) 1);
        assertTrue(Start.parse(old).isEmpty());
        assertTrue(Start.parse(new CompoundTag()).isEmpty());
    }

    @Test
    void aBrokenBoxIsTreatedAsMissing() {
        CompoundTag tag = full();
        tag.putIntArray("launch_box", new int[]{1, 2, 3});
        assertTrue(Start.parse(tag).isEmpty());
    }

    @Test
    void absentOptionalPartsFallBackToTheLegacyOnes() {
        CompoundTag tag = new CompoundTag();
        tag.putIntArray("launch_box", new int[]{0, 0, 0, 1, 1, 1});
        Start start = Start.parse(tag).orElseThrow();
        assertTrue(start.cabin().isEmpty());
        assertTrue(start.cradle().isEmpty());
        assertTrue(start.screw().isEmpty());
        assertEquals(Start.LEGACY.pod(), start.pod());
        assertEquals(Start.LEGACY.firstAirlock(), start.firstAirlock());
    }

    @Test
    void theLegacyStartIsTheOldSaucer() {
        assertEquals(new Start.IntBox(-13, -2, -14, 14, 8, 14), Start.LEGACY.launchBox());
        assertEquals(new BlockPos(-16, -1, 0), Start.LEGACY.pod());
        assertEquals(new BlockPos(575, -12, 127), Start.LEGACY.firstAirlock());
        assertTrue(Start.LEGACY.cradle().isEmpty() && Start.LEGACY.screw().isEmpty() && Start.LEGACY.cabin().isEmpty());
    }

    @Test
    void theBoxMovesWithTheSpawn() {
        Start.IntBox box = new Start.IntBox(-1, -2, -3, 4, 5, 6).offset(new BlockPos(10, 20, 30));
        assertEquals(new BlockPos(9, 18, 27), box.min());
        assertEquals(new BlockPos(14, 25, 36), box.max());
        assertTrue(box.contains(new BlockPos(9, 18, 27)));
        assertTrue(box.contains(new BlockPos(14, 25, 36)));
        assertFalse(box.contains(new BlockPos(15, 25, 36)));
    }

    @Test
    void theScrewIsNineDistinctCellsAcrossTheShip() {
        BlockPos centre = new BlockPos(-11, 5, 0);
        var cells = Start.screwCells(centre);
        assertEquals(Start.SCREW_BLADES, cells.size());
        assertEquals(Start.SCREW_BLADES, new HashSet<>(cells).size());
        assertTrue(cells.stream().allMatch(c -> c.getX() == centre.getX()));
        assertTrue(cells.contains(centre));
        assertTrue(cells.contains(new BlockPos(-11, 6, 1)) && cells.contains(new BlockPos(-11, 4, -1)));
    }
}
