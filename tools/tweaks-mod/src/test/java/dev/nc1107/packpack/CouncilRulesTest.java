package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.util.HashSet;
import java.util.List;
import java.util.regex.Pattern;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import org.junit.jupiter.api.Test;

class CouncilRulesTest {
    private static final Pattern EARLY_METAL = Pattern.compile("minecraft:(iron|golden|diamond|netherite|chainmail)_.*|minecraft:(iron|gold|copper)_(ingot|nugget|block)|minecraft:diamond|gtceu:.*_ingot");

    @Test
    void aBoardHasOneRequestPerSlotAndNoneTwice() {
        for (long epoch = 0; epoch < 200; epoch++) {
            List<CouncilRules.Request> board = CouncilRules.board(12345L, epoch);
            assertEquals(CouncilRules.SLOTS, board.size());
            assertEquals(CouncilRules.SLOTS, new HashSet<>(board).size());
        }
    }

    @Test
    void aBoardDrawsEachSlotFromItsTier() {
        List<CouncilRules.Request> board = CouncilRules.board(99L, 7);
        for (int slot = 0; slot < CouncilRules.SLOTS; slot++) {
            assertTrue(CouncilRules.TIERS.get(CouncilRules.SLOT_TIERS[slot]).contains(board.get(slot)));
        }
    }

    @Test
    void theSameDayAndTerminalGiveTheSameBoard() {
        assertEquals(CouncilRules.board(5L, 40), CouncilRules.board(5L, 40));
    }

    @Test
    void theBoardRotatesWithTheDayAndDiffersBetweenDomes() {
        HashSet<List<CouncilRules.Request>> days = new HashSet<>();
        HashSet<List<CouncilRules.Request>> domes = new HashSet<>();
        for (int i = 0; i < 30; i++) {
            days.add(CouncilRules.board(77L, i));
            domes.add(CouncilRules.board(1000L + i * 7919L, 3));
        }
        assertTrue(days.size() > 10, "days " + days.size());
        assertTrue(domes.size() > 10, "domes " + domes.size());
    }

    @Test
    void everyRequestIsEventuallyPosted() {
        HashSet<CouncilRules.Request> seen = new HashSet<>();
        for (long epoch = 0; epoch < 400; epoch++) {
            seen.addAll(CouncilRules.board(31L, epoch));
        }
        CouncilRules.TIERS.forEach(tier -> assertTrue(seen.containsAll(tier)));
    }

    @Test
    void theDayTurnsEveryTwentyThousandTicksAndShiftMovesIt() {
        assertEquals(0, CouncilRules.epoch(23_999, 0));
        assertEquals(1, CouncilRules.epoch(24_000, 0));
        assertEquals(6, CouncilRules.epoch(24_000, 5));
    }

    @Test
    void aLedgerKeepsItsCountsInADayAndClearsThemInTheNext() {
        CouncilRules.Ledger ledger = new CouncilRules.Ledger();
        ledger.roll(4);
        ledger.filled[1] = 2;
        ledger.bought.put("hull", 3);
        ledger.roll(4);
        assertEquals(2, ledger.filled[1]);
        assertEquals(3, ledger.bought("hull"));
        ledger.roll(5);
        assertEquals(0, ledger.filled[1]);
        assertEquals(0, ledger.bought("hull"));
    }

    @Test
    void requestsPayLessThanTheWaresCost() {
        int cheapest = CouncilRules.TIERS.stream().flatMap(List::stream).mapToInt(CouncilRules.Request::coins).min().orElseThrow();
        int hullStack = CouncilRules.WARES.stream().filter(w -> w.key().equals("hull")).findFirst().orElseThrow().price();
        assertTrue(cheapest >= 1);
        assertTrue(hullStack >= 2 * cheapest, "a stack of plating takes at least two requests");
        for (List<CouncilRules.Request> tier : CouncilRules.TIERS) {
            assertTrue(tier.stream().allMatch(r -> r.coins() > 0 && r.count() > 0));
        }
    }

    @Test
    void theHardTiersPayMoreThanTheEasyOnes() {
        int easy = CouncilRules.TIERS.get(0).stream().mapToInt(CouncilRules.Request::coins).max().orElseThrow();
        int hard = CouncilRules.TIERS.get(2).stream().mapToInt(CouncilRules.Request::coins).min().orElseThrow();
        assertTrue(hard > easy);
    }

    @Test
    void noWareIsAnEarlyMetalOrADiamond() {
        for (CouncilRules.Ware ware : CouncilRules.WARES) {
            assertFalse(EARLY_METAL.matcher(ware.item()).matches(), ware.item());
        }
        for (var levels : CouncilRules.VILLAGER_TRADES.values()) {
            levels.forEach(trades -> trades.forEach(t -> assertFalse(EARLY_METAL.matcher(t.get()).matches(), t.get())));
        }
        CouncilRules.OTHER_TRADES.forEach(trades -> trades.forEach(t -> assertFalse(EARLY_METAL.matcher(t.get()).matches(), t.get())));
    }

    @Test
    void waresHaveUniqueKeysAndRealLimits() {
        HashSet<String> keys = new HashSet<>();
        for (CouncilRules.Ware ware : CouncilRules.WARES) {
            assertTrue(keys.add(ware.key()));
            assertTrue(ware.limit() > 0 && ware.price() > 0 && ware.count() > 0);
        }
    }

    @Test
    void villagerTradesPayAndChargeInCoins() {
        for (var levels : CouncilRules.VILLAGER_TRADES.values()) {
            levels.forEach(trades -> trades.forEach(t ->
                    assertTrue(t.give().equals(CouncilRules.COIN) || t.get().equals(CouncilRules.COIN), t.toString())));
        }
    }

    @Test
    void theTerminalSitsOverTheCacheBarrelOnTheWestDoor() {
        // The first dome: its centre east of the door, so the door looks west (out) and the barrel is two in and one north.
        BlockPos door = new BlockPos(600, -40, 120);
        BlockPos centre = new BlockPos(660, -40, 140);
        CouncilSite.Spot spot = CouncilSite.of(centre, door);
        assertEquals(Direction.WEST, CouncilSite.out(centre, door));
        assertEquals(new BlockPos(602, -40, 119), spot.barrel());
        assertEquals(spot.barrel().above(), spot.pos());
        assertEquals(Direction.SOUTH, spot.facing());
    }

    @Test
    void theTerminalFollowsTheDoorToAnySide() {
        BlockPos centre = new BlockPos(0, 0, 0);
        for (Direction out : Direction.Plane.HORIZONTAL) {
            BlockPos door = new BlockPos(out.getStepX() * 70 + out.getClockWise().getStepX() * 5, 1, out.getStepZ() * 70 + out.getClockWise().getStepZ() * 5);
            CouncilSite.Spot spot = CouncilSite.of(centre, door);
            assertEquals(out, CouncilSite.out(centre, door));
            assertNotEquals(spot.barrel(), door);
            assertEquals(door.relative(out.getOpposite(), 2).relative(out.getClockWise()), spot.barrel());
        }
    }
}
