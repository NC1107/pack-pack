package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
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
        ledger.fill(1);
        ledger.fill(1);
        ledger.bought.put("hull", 3);
        ledger.roll(4);
        assertEquals(2, ledger.filled(1));
        assertEquals(3, ledger.bought("hull"));
        ledger.roll(5);
        assertEquals(0, ledger.filled(1));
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

    @Test
    void aRequestStaysUpForItsHoldAndTheSlotsTurnOverOnDifferentDays() {
        int differentDays = 0;
        int cycles = 0;
        for (long key = 1; key <= 40; key++) {
            for (int slot = 0; slot < CouncilRules.SLOTS; slot++) {
                for (long epoch = 1; epoch < 60; epoch++) {
                    CouncilRules.Request now = CouncilRules.board(key * 977, epoch).get(slot);
                    if (!now.equals(CouncilRules.board(key * 977, epoch - 1).get(slot))) {
                        for (int held = 1; held < CouncilRules.HOLD_DAYS; held++) {
                            assertEquals(now, CouncilRules.board(key * 977, epoch + held).get(slot), "key " + key + " slot " + slot + " day " + epoch);
                        }
                    }
                }
            }
            HashSet<Long> turnDays = new HashSet<>();
            for (int slot = 0; slot < CouncilRules.SLOTS; slot++) {
                for (long epoch = 1; epoch < CouncilRules.HOLD_DAYS + 1; epoch++) {
                    int s = slot;
                    long day = epoch;
                    if (!CouncilRules.board(key * 977, day).get(s).equals(CouncilRules.board(key * 977, day - 1).get(s))) {
                        turnDays.add(day);
                    }
                }
            }
            differentDays += turnDays.size();
            cycles++;
        }
        assertTrue(differentDays > cycles, "the four slots must not all turn over together: " + differentDays + " over " + cycles);
    }

    @Test
    void everyRequestPaysItsValueInCoinsWithinWhatRoundingCosts() {
        for (List<CouncilRules.Request> tier : CouncilRules.TIERS) {
            for (CouncilRules.Request request : tier) {
                Integer unit = CouncilRules.VALUES.get(request.item());
                assertTrue(unit != null, request.item() + " has no value");
                double fair = request.count() * unit / (double) CouncilRules.UNITS_PER_COIN;
                assertTrue(request.coins() >= fair * 0.6 && request.coins() <= fair * 1.4,
                        request.item() + " pays " + request.coins() + " for " + fair + " coins of effort");
            }
        }
    }

    @Test
    void hardGoodsPayMoreForTheSameWeightThanKelpAndFish() {
        double kelp = CouncilRules.TIERS.get(0).stream().filter(r -> r.item().equals("minecraft:dried_kelp_block")).findFirst().orElseThrow().coins() / 16.0;
        double rubber = CouncilRules.TIERS.get(2).stream().filter(r -> r.item().equals("gtceu:rubber_ingot")).findFirst().orElseThrow().coins() / 4.0;
        double tin = CouncilRules.TIERS.get(1).stream().filter(r -> r.item().equals("gtceu:tin_dust")).findFirst().orElseThrow().coins() / 4.0;
        assertTrue(rubber > 5 * kelp && tin > 5 * kelp, "rubber " + rubber + " and tin " + tin + " against a kelp block's " + kelp);
    }

    /** The coins an item costs to buy, per piece, from the wares and the villagers' sales; the board's and villagers' buying prices are what it earns. */
    @Test
    void noLoopOfBuyingAndHandingInMakesCoins() {
        Map<String, Double> cheapestBuy = new HashMap<>();
        Map<String, Double> dearestSell = new HashMap<>();
        for (CouncilRules.Ware ware : CouncilRules.WARES) {
            cheapestBuy.merge(ware.item(), ware.price() / (double) ware.count(), Math::min);
        }
        for (var tier : CouncilRules.TIERS) {
            tier.forEach(r -> dearestSell.merge(r.item(), r.coins() / (double) r.count(), Math::max));
        }
        java.util.stream.Stream.concat(CouncilRules.VILLAGER_TRADES.values().stream().flatMap(List::stream).flatMap(List::stream),
                CouncilRules.OTHER_TRADES.stream().flatMap(List::stream)).forEach(t -> {
            if (t.give().equals(CouncilRules.COIN)) {
                cheapestBuy.merge(t.get(), t.giveCount() / (double) t.getCount(), Math::min);
            } else {
                dearestSell.merge(t.give(), t.getCount() / (double) t.giveCount(), Math::max);
            }
        });
        for (var buy : cheapestBuy.entrySet()) {
            Double sell = dearestSell.get(buy.getKey());
            assertTrue(sell == null || sell <= buy.getValue() + 1e-9, buy.getKey() + " is bought for " + buy.getValue() + " a piece and paid " + sell);
        }
        assertTrue(dearestSell.keySet().stream().anyMatch(cheapestBuy::containsKey), "the check must meet an item both ways");
    }

    private static final Map<String, Integer> PART_TIER = Map.of("gtceu:vacuum_tube", 1, "gtceu:steel_plate", 1, "gtceu:basic_electronic_circuit", 2);

    @Test
    void everyWareNamesTheTierItBelongsToAndItsPartIsNotOfAHigherOne() {
        for (CouncilRules.Ware ware : CouncilRules.WARES) {
            int rank = CouncilRules.PROOFS.indexOf(ware.needs());
            assertTrue(rank >= 0, ware.key() + " needs " + ware.needs());
            if (ware.part() != null) {
                Integer partTier = PART_TIER.get(ware.part().item());
                assertTrue(partTier != null, ware.part().item() + " is not placed in a tier");
                assertTrue(partTier <= rank, ware.key() + " asks for a " + ware.part().item() + " but opens at tier " + rank);
            }
            if (ware.kind() != CouncilRules.Kind.PLAIN && ware.kind() != CouncilRules.Kind.FULL_BACKTANK && ware.kind() != CouncilRules.Kind.VENT_CHART) {
                assertTrue(ware.price() >= 25, ware.key() + " is cheap for fabricator work");
                assertTrue(rank >= 1, ware.key() + " is open before any tier is proven");
            }
        }
    }

    @Test
    void theBagsAndTheDeeperTankOpenAtTheirOwnTier() {
        Map<CouncilRules.Kind, String> tiers = Map.of(CouncilRules.Kind.BAG_STEAM, CouncilRules.STEAM, CouncilRules.Kind.BAG_LV, CouncilRules.LV,
                CouncilRules.Kind.BAG_MV, CouncilRules.MV, CouncilRules.Kind.DEEP_TANK_II, CouncilRules.LV);
        for (CouncilRules.Ware ware : CouncilRules.WARES) {
            if (tiers.containsKey(ware.kind())) {
                assertEquals(tiers.get(ware.kind()), ware.needs(), ware.key());
            }
        }
    }

    @Test
    void aWareIsOpenToThoseWhoProvedItsTierOnly() {
        CouncilRules.Ware lv = CouncilRules.WARES.stream().filter(w -> w.key().equals("bag_lv")).findFirst().orElseThrow();
        assertFalse(CouncilRules.open(lv, java.util.Set.of(CouncilRules.DOME, CouncilRules.STEAM)));
        assertTrue(CouncilRules.open(lv, java.util.Set.of(CouncilRules.LV)));
    }

    @Test
    void aLedgerCopiedBeforeAnotherBuyerSpentTheLastOfAWareIsNotTheLiveOne() {
        CouncilRules.Ware tank = CouncilRules.WARES.stream().filter(w -> w.limit() == 1).findFirst().orElseThrow();
        CouncilRules.Ledger live = new CouncilRules.Ledger();
        live.roll(5);
        int shown = live.bought(tank.key());
        assertTrue(live.canBuy(tank));
        live.bought.merge(tank.key(), 1, Integer::sum);
        assertEquals(0, shown);
        assertFalse(live.canBuy(tank));
    }

    @Test
    void aRequestIsFilledAtMostFillsTimesAndANewDayOpensItAgain() {
        CouncilRules.Ledger live = new CouncilRules.Ledger();
        live.roll(1);
        for (int fill = 0; fill < CouncilRules.FILLS; fill++) {
            assertTrue(live.canFill(0));
            live.fill(0);
        }
        assertFalse(live.canFill(0));
        assertTrue(live.canFill(1));
        live.roll(2);
        assertTrue(live.canFill(0));
    }

    @Test
    void whatAPlayerCanEarnInADayAtOneTerminalIsWhatTheTerminalAlwaysAllowedOne() {
        int ceiling = 0;
        for (int slot = 0; slot < CouncilRules.SLOTS; slot++) {
            ceiling += CouncilRules.TIERS.get(CouncilRules.SLOT_TIERS[slot]).stream().mapToInt(CouncilRules.Request::coins).max().orElseThrow() * CouncilRules.FILLS;
        }
        for (long epoch = 0; epoch < 60; epoch++) {
            int income = CouncilRules.requests(31L, epoch).stream().mapToInt(r -> r.coins() * CouncilRules.FILLS).sum();
            assertTrue(income <= ceiling, "income " + income);
        }
        assertEquals(28, ceiling);
    }

    @Test
    void theDomesBoardIsTheSameForEveryPlayerAndTheWaresAreTheSameAtEveryTerminalForNow() {
        assertEquals(CouncilRules.board(5L, 40), CouncilRules.requests(5L, 40));
        assertEquals(CouncilRules.WARES, CouncilRules.waresAt(5L));
        assertEquals(CouncilRules.WARES, CouncilRules.waresAt(6L));
    }
}
