package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import net.minecraft.nbt.CompoundTag;
import org.junit.jupiter.api.Test;

class VoyageRuleTest {

    @Test
    void aShipAtTheGlassIsWithinReachAndOneFarOutIsNot() {
        double radius = 68;
        assertTrue(VoyageRule.withinReach(Math.pow(radius + 20, 2), radius));
        assertTrue(VoyageRule.withinReach(Math.pow(radius + VoyageRule.MARGIN_BLOCKS - 1, 2), radius));
        assertFalse(VoyageRule.withinReach(Math.pow(radius + VoyageRule.MARGIN_BLOCKS + 1, 2), radius));
    }

    @Test
    void theMarginCoversWhereTheVoyageStopsTheShip() {
        assertTrue(VoyageRule.MARGIN_BLOCKS >= 20 + 10, "the tier stops within 20 blocks of the airlock, which sits at the glass");
    }

    @Test
    void aStampIsGoodForTheWindowAndNoLonger() {
        CompoundTag persisted = new CompoundTag();
        assertFalse(VoyageRule.recentlyAboardNear(persisted, 0));
        VoyageRule.rememberAboardNear(persisted, 0);
        assertTrue(VoyageRule.recentlyAboardNear(persisted, 0), "game time 0 is a time like any other");
        assertTrue(VoyageRule.recentlyAboardNear(persisted, VoyageRule.WINDOW_TICKS));
        assertFalse(VoyageRule.recentlyAboardNear(persisted, VoyageRule.WINDOW_TICKS + 1));
    }

    @Test
    void forgettingTheStampTakesTheVoyageBackToUnearned() {
        CompoundTag persisted = new CompoundTag();
        VoyageRule.rememberAboardNear(persisted, 500);
        VoyageRule.forget(persisted);
        assertFalse(VoyageRule.recentlyAboardNear(persisted, 501));
    }
}
