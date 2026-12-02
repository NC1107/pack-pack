package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import net.minecraft.core.BlockPos;
import org.junit.jupiter.api.Test;

class BatteryRegistryTest {
    private static final BlockPos THRUSTER = new BlockPos(100, 5, 40);

    @Test
    void answersWithTheBatteriesInReachOnly() {
        BatteryRegistry registry = new BatteryRegistry();
        registry.add(new BlockPos(110, 5, 40));
        registry.add(new BlockPos(100, 21, 40));
        registry.add(new BlockPos(100, 22, 40));
        registry.add(new BlockPos(5_000_000, 5, 40));
        assertEquals(2, registry.within(THRUSTER, ThrusterRule.BATTERY_REACH).size());
        assertTrue(registry.within(THRUSTER, ThrusterRule.BATTERY_REACH).contains(new BlockPos(100, 21, 40)), "16 blocks is in reach");
        assertFalse(registry.within(THRUSTER, ThrusterRule.BATTERY_REACH).contains(new BlockPos(100, 22, 40)));
    }

    @Test
    void aRemovedBatteryIsGoneAndAddingTwiceKeepsOne() {
        BatteryRegistry registry = new BatteryRegistry();
        BlockPos battery = new BlockPos(98, 5, 40);
        registry.add(battery);
        registry.add(new BlockPos(98, 5, 40));
        assertEquals(1, registry.size());
        registry.remove(new BlockPos(98, 5, 40));
        assertTrue(registry.within(THRUSTER, 16).isEmpty());
    }

    @Test
    void aChunkIsForgottenWhole() {
        BatteryRegistry registry = new BatteryRegistry();
        registry.add(new BlockPos(96, 5, 32));
        registry.add(new BlockPos(111, 80, 47));
        registry.add(new BlockPos(112, 5, 32));
        registry.removeChunk(6, 2);
        assertEquals(1, registry.size());
        assertEquals(new BlockPos(112, 5, 32), registry.within(new BlockPos(112, 5, 32), 1).get(0));
    }

    @Test
    void aBatteryInAShipsPlotIsFoundFromAThrusterInTheSamePlot() {
        BatteryRegistry registry = new BatteryRegistry();
        BlockPos thruster = new BlockPos(-21_000_000, 4, 21_000_000);
        registry.add(new BlockPos(-21_000_000 + 7, 3, 21_000_000 - 2));
        registry.add(new BlockPos(100, 5, 40));
        assertEquals(1, registry.within(thruster, ThrusterRule.BATTERY_REACH).size());
        assertEquals(0, registry.within(new BlockPos(100, 5, 40).offset(0, 0, 100), ThrusterRule.BATTERY_REACH).size());
    }
}
