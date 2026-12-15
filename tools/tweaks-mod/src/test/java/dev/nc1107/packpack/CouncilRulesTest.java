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
        for (CouncilRules.Ware ware : everyWare()) {
            assertFalse(EARLY_METAL.matcher(ware.item()).matches(), ware.item());
        }
        for (var levels : CouncilRules.VILLAGER_TRADES.values()) {
            levels.forEach(trades -> trades.forEach(t -> assertFalse(EARLY_METAL.matcher(t.get()).matches(), t.get())));
        }
        CouncilRules.OTHER_TRADES.forEach(trades -> trades.forEach(t -> assertFalse(EARLY_METAL.matcher(t.get()).matches(), t.get())));
    }

    @Test
    void aPriceAboveOneStackIsAStackInTheSlotAndTheRestFromThePockets() {
        for (CouncilRules.Ware ware : CouncilRules.WARES) {
            assertEquals(ware.price(), CouncilRules.slotCoins(ware.price()) + CouncilRules.surcharge(ware.price()), ware.key());
            assertTrue(CouncilRules.slotCoins(ware.price()) <= CouncilRules.COIN_SLOT_MAX, ware.key());
        }
        assertEquals(64, CouncilRules.slotCoins(140));
        assertEquals(76, CouncilRules.surcharge(140));
        assertEquals(26, CouncilRules.surcharge(90));
        assertEquals(0, CouncilRules.surcharge(64));
        assertEquals(0, CouncilRules.surcharge(25));
        assertTrue(CouncilRules.WARES.stream().anyMatch(w -> CouncilRules.surcharge(w.price()) > 0));
        assertEquals(128, CouncilRules.slotCoins(256) + 64);
        assertEquals(236, CouncilRules.surcharge(300));
        assertEquals(CouncilRules.COIN_SLOT_MAX, CouncilRules.slotCoins(300));
    }

    @Test
    void theMvBagStaysOffTheTerminalWhileTheSwitchIsOff() {
        assertEquals(CouncilRules.MV_WARES_LISTED, CouncilRules.WARES.stream().anyMatch(w -> w.kind() == CouncilRules.Kind.BAG_MV));
        assertEquals(CouncilRules.MV_WARES_LISTED, everyWare().stream().anyMatch(w -> CouncilRules.MV.equals(w.needs())));
    }

    @Test
    void waresHaveUniqueKeysAndRealLimits() {
        HashSet<String> keys = new HashSet<>();
        for (CouncilRules.Ware ware : everyWare()) {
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

    private static List<CouncilRules.Ware> everyWare() {
        List<CouncilRules.Ware> wares = new java.util.ArrayList<>(CouncilRules.WARES);
        CouncilSpecialties.ALL.forEach(specialty -> wares.addAll(specialty.wares()));
        return wares;
    }

    private static List<CouncilRules.Request> everyRequest() {
        List<CouncilRules.Request> requests = new java.util.ArrayList<>();
        CouncilRules.TIERS.forEach(requests::addAll);
        CouncilSpecialties.ALL.forEach(specialty -> requests.add(specialty.wanted()));
        return requests;
    }

    /** The coins an item costs to buy, per piece, at any dome or from any villager; what the board and the villagers pay for it is what it earns. */
    @Test
    void noLoopOfBuyingAndHandingInMakesCoinsAtOneDomeOrAcrossDomes() {
        Map<String, Double> cheapestBuy = new HashMap<>();
        Map<String, Double> dearestSell = new HashMap<>();
        for (CouncilRules.Ware ware : everyWare()) {
            cheapestBuy.merge(ware.item(), ware.price() / (double) ware.count(), Math::min);
        }
        for (CouncilRules.Request r : everyRequest()) {
            dearestSell.merge(r.item(), r.coins() / (double) r.count(), Math::max);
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
        for (CouncilRules.Ware ware : everyWare()) {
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
        int core = 0;
        for (int slot = 0; slot < CouncilRules.SLOTS; slot++) {
            core += CouncilRules.TIERS.get(CouncilRules.SLOT_TIERS[slot]).stream().mapToInt(CouncilRules.Request::coins).max().orElseThrow() * CouncilRules.FILLS;
        }
        int special = CouncilSpecialties.ALL.stream().mapToInt(s -> s.wanted().coins()).max().orElseThrow() * CouncilRules.FILLS;
        for (long epoch = 0; epoch < 60; epoch++) {
            int income = CouncilRules.requests(31L, epoch).stream().mapToInt(r -> r.coins() * CouncilRules.FILLS).sum();
            assertTrue(income <= core + special, "income " + income);
        }
        assertEquals(28, core);
        assertEquals(16, special);
    }

    private static long terminalOf(CouncilSpecialties.Cell cell) {
        return new BlockPos(CouncilSpecialties.centreX(cell) - 70, -40, CouncilSpecialties.centreZ(cell)).asLong();
    }

    private static final CouncilSpecialties.Cell FIRST = new CouncilSpecialties.Cell(0, 0);

    @Test
    void theBoardIsTheSameForEveryPlayerAndTheDomeHasTheCoreRequestsAndItsSpecialtys() {
        List<CouncilRules.Request> requests = CouncilRules.requests(5L, 40);
        assertEquals(CouncilRules.REQUEST_SLOTS, requests.size());
        assertEquals(CouncilRules.board(5L, 40), requests.subList(0, CouncilRules.SLOTS));
        assertEquals(CouncilSpecialties.at(5L).wanted(), requests.get(CouncilRules.SLOTS));
        assertEquals(requests, CouncilRules.requests(5L, 40));
    }

    @Test
    void everyDomeSellsTheCoreWaresFirstAndInOrderThenItsOwn() {
        for (int x = -3; x <= 3; x++) {
            for (int z = -3; z <= 3; z++) {
                long terminal = terminalOf(new CouncilSpecialties.Cell(x, z));
                List<CouncilRules.Ware> wares = CouncilRules.waresAt(terminal);
                assertEquals(CouncilRules.WARES, wares.subList(0, CouncilRules.WARES.size()));
                assertEquals(CouncilSpecialties.at(terminal).wares(), wares.subList(CouncilRules.WARES.size(), wares.size()));
            }
        }
    }

    @Test
    void aTerminalBelongsToTheDomeItStandsIn() {
        assertEquals(FIRST, CouncilSpecialties.cellOf(new BlockPos(602, -40, 119).asLong()));
        assertEquals(new CouncilSpecialties.Cell(1, 0), CouncilSpecialties.cellOf(terminalOf(new CouncilSpecialties.Cell(1, 0))));
        assertEquals(new CouncilSpecialties.Cell(-2, 3), CouncilSpecialties.cellOf(terminalOf(new CouncilSpecialties.Cell(-2, 3))));
        assertTrue(CouncilSpecialties.hasDome(FIRST));
        assertFalse(CouncilSpecialties.hasDome(new CouncilSpecialties.Cell(-1, 0)));
    }

    private static final int[][] EIGHT = {{1, 0}, {-1, 0}, {0, 1}, {0, -1}, {1, 1}, {1, -1}, {-1, 1}, {-1, -1}};
    private static final int[][] FOUR = {{1, 0}, {-1, 0}, {0, 1}, {0, -1}};

    @Test
    void aDomeDiffersFromEveryOneRoundItInSpecialtyWhateverTheSalt() {
        for (long salt = 0; salt < 200; salt++) {
            for (int x = -12; x <= 12; x++) {
                for (int z = -12; z <= 12; z++) {
                    String here = CouncilSpecialties.specialtyOf(new CouncilSpecialties.Cell(x, z), salt).key();
                    for (int[] step : EIGHT) {
                        assertNotEquals(here, CouncilSpecialties.specialtyOf(new CouncilSpecialties.Cell(x + step[0], z + step[1]), salt).key(), "salt " + salt + " at " + x + "," + z);
                    }
                }
            }
        }
    }

    @Test
    void theFourDomesBesideADomeHaveTheFourOtherSpecialties() {
        for (long salt = 0; salt < 200; salt++) {
            for (int x = -6; x <= 6; x++) {
                for (int z = -6; z <= 6; z++) {
                    java.util.Set<String> seen = new HashSet<>();
                    seen.add(CouncilSpecialties.specialtyOf(new CouncilSpecialties.Cell(x, z), salt).key());
                    for (int[] step : FOUR) {
                        seen.add(CouncilSpecialties.specialtyOf(new CouncilSpecialties.Cell(x + step[0], z + step[1]), salt).key());
                    }
                    assertEquals(CouncilSpecialties.ALL.size(), seen.size());
                }
            }
        }
    }

    @Test
    void everySpecialtyIsMetWithinTwoDomesOfAnyDomeThatExists() {
        for (int x = -15; x <= 15; x++) {
            for (int z = -15; z <= 15; z++) {
                CouncilSpecialties.Cell here = new CouncilSpecialties.Cell(x, z);
                if (!CouncilSpecialties.hasDome(here)) {
                    continue;
                }
                java.util.Set<String> met = new HashSet<>();
                for (int dx = -2; dx <= 2; dx++) {
                    for (int dz = -2; dz <= 2; dz++) {
                        CouncilSpecialties.Cell there = new CouncilSpecialties.Cell(x + dx, z + dz);
                        if (Math.abs(dx) + Math.abs(dz) <= 2 && CouncilSpecialties.hasDome(there)) {
                            met.add(CouncilSpecialties.specialtyOf(there, CouncilSpecialties.SALT).key());
                        }
                    }
                }
                assertEquals(CouncilSpecialties.ALL.size(), met.size(), "at " + x + "," + z);
            }
        }
    }

    @Test
    void theSpecialtiesAreSharedOutEvenly() {
        for (long salt : new long[] {CouncilSpecialties.SALT, 1, 77, 123456789}) {
            Map<String, Integer> counts = new HashMap<>();
            for (int x = -20; x < 20; x++) {
                for (int z = -20; z < 20; z++) {
                    counts.merge(CouncilSpecialties.specialtyOf(new CouncilSpecialties.Cell(x, z), salt).key(), 1, Integer::sum);
                }
            }
            assertEquals(CouncilSpecialties.ALL.size(), counts.size());
            counts.values().forEach(count -> assertTrue(count >= 300 && count <= 340, "a specialty has " + count + " of 1600"));
        }
    }

    @Test
    void aDomesNameAndSpecialtyDoNotChangeAndSaltsDealThemDifferently() {
        assertEquals(CouncilSpecialties.nameAt(terminalOf(FIRST)), CouncilSpecialties.nameAt(terminalOf(FIRST)));
        HashSet<String> firstDomes = new HashSet<>();
        for (long salt = 0; salt < 50; salt++) {
            firstDomes.add(CouncilSpecialties.specialtyOf(FIRST, salt).key());
        }
        assertTrue(firstDomes.size() >= 4, "first domes " + firstDomes);
    }

    @Test
    void domesBesideEachOtherHaveDifferentNames() {
        HashSet<String> names = new HashSet<>();
        for (int x = -12; x <= 12; x++) {
            for (int z = -12; z <= 12; z++) {
                CouncilSpecialties.Cell here = new CouncilSpecialties.Cell(x, z);
                names.add(CouncilSpecialties.nameOf(here, CouncilSpecialties.SALT));
                for (int[] step : EIGHT) {
                    assertNotEquals(CouncilSpecialties.nameOf(here, CouncilSpecialties.SALT),
                            CouncilSpecialties.nameOf(new CouncilSpecialties.Cell(x + step[0], z + step[1]), CouncilSpecialties.SALT), x + "," + z);
                }
            }
        }
        assertTrue(names.size() > 100, "names " + names.size());
    }

    @Test
    void theNeighboursListedAreTheFourSidesWithTheirBearingAndDistance() {
        long terminal = terminalOf(FIRST);
        List<CouncilSpecialties.Neighbour> near = CouncilSpecialties.neighbours(terminal);
        assertEquals(3, near.size(), "the domes west of the first are inside the free radius of the origin");
        assertTrue(near.stream().allMatch(n -> n.distance() >= 1000 && n.distance() <= 1200), near.toString());
        CouncilSpecialties.Neighbour east = near.stream().filter(n -> n.name().equals(CouncilSpecialties.nameOf(new CouncilSpecialties.Cell(1, 0), CouncilSpecialties.SALT))).findFirst().orElseThrow();
        assertEquals(CouncilSpecialties.specialtyOf(new CouncilSpecialties.Cell(1, 0), CouncilSpecialties.SALT), east.specialty());
        assertTrue(east.bearing() >= 85 && east.bearing() <= 95, "east is " + east.bearing());
        assertEquals(4, CouncilSpecialties.neighbours(terminalOf(new CouncilSpecialties.Cell(5, 5))).size());
    }

    @Test
    void aSpecialtysWaresAreItsAloneAndCoreRequestsNeverAskForThem() {
        java.util.Set<String> core = new HashSet<>();
        CouncilRules.WARES.forEach(w -> core.add(w.item()));
        java.util.Set<String> asked = new HashSet<>();
        everyRequest().forEach(r -> asked.add(r.item()));
        java.util.Set<String> sold = new HashSet<>();
        for (CouncilSpecialties.Specialty specialty : CouncilSpecialties.ALL) {
            assertFalse(specialty.wares().isEmpty());
            for (CouncilRules.Ware ware : specialty.wares()) {
                assertTrue(ware.key().startsWith(specialty.key() + "_"), ware.key());
                assertEquals(CouncilRules.Kind.PLAIN, ware.kind());
                assertEquals(CouncilRules.DOME, ware.needs());
                assertTrue(sold.add(ware.item()), ware.item() + " is sold by two specialties");
                assertFalse(core.contains(ware.item()), ware.item() + " is a core ware");
                assertFalse(asked.contains(ware.item()), ware.item() + " is asked for by a request");
            }
            assertFalse(sold.contains(specialty.wanted().item()), specialty.wanted().item());
        }
        CouncilRules.VILLAGER_TRADES.values().stream().flatMap(List::stream).flatMap(List::stream)
                .filter(t -> t.give().equals(CouncilRules.COIN)).forEach(t -> assertFalse(sold.contains(t.get())));
    }

    @Test
    void aSpecialtyRequestPaysMoreThanTheCoreWouldForTheSameEffortButNotWildlyMore() {
        java.util.Set<String> wanted = new HashSet<>();
        for (CouncilSpecialties.Specialty specialty : CouncilSpecialties.ALL) {
            CouncilRules.Request request = specialty.wanted();
            assertTrue(wanted.add(request.item()), "two specialties want " + request.item());
            Integer unit = CouncilRules.VALUES.get(request.item());
            assertTrue(unit != null, request.item() + " has no value");
            double fair = request.count() * unit / (double) CouncilRules.UNITS_PER_COIN;
            assertTrue(request.coins() >= fair * 1.2 && request.coins() <= fair * 1.6, request.item() + " pays " + request.coins() + " for " + fair);
            for (List<CouncilRules.Request> tier : CouncilRules.TIERS) {
                assertFalse(tier.stream().anyMatch(r -> r.item().equals(request.item())), request.item() + " is a core request");
            }
        }
    }

    @Test
    void aSpecialtyBoardNeverRepeatsARequest() {
        for (long epoch = 0; epoch < 50; epoch++) {
            for (CouncilSpecialties.Specialty specialty : CouncilSpecialties.ALL) {
                List<CouncilRules.Request> board = new java.util.ArrayList<>(CouncilRules.board(9L, epoch));
                board.add(specialty.wanted());
                assertEquals(board.size(), new HashSet<>(board).size());
            }
        }
    }

    @Test
    void theBlackBoxIsBoughtOutsideTheRequestsAndNothingSellsItOrAsksForIt() {
        assertEquals(1, CouncilRules.BUYBACKS.size());
        CouncilRules.Buyback box = CouncilRules.BUYBACKS.get(0);
        assertEquals("packpack_tweaks:black_box", box.item());
        assertTrue(box.coins() >= 10 && box.coins() <= 14, "a good sum, a few requests' worth");
        assertTrue(box.coins() < CouncilRules.WARES.stream().filter(w -> w.key().equals("bag_steam")).findFirst().orElseThrow().price());
        assertTrue(box.limit() >= 1 && box.limit() <= 8);
        assertTrue(everyWare().stream().noneMatch(w -> w.item().equals(box.item())));
        assertTrue(everyRequest().stream().noneMatch(r -> r.item().equals(box.item())));
        CouncilRules.VILLAGER_TRADES.values().stream().flatMap(List::stream).flatMap(List::stream)
                .forEach(t -> assertFalse(t.give().equals(box.item()) || t.get().equals(box.item())));
        assertFalse(CouncilRules.VALUES.containsKey(box.item()));
        assertNotEquals(box.ledgerKey(), CouncilRules.WARES.get(0).key());
        assertTrue(everyWare().stream().noneMatch(w -> w.key().equals(box.ledgerKey())));
    }

    @Test
    void aBlackBoxSaleCountsAgainstItsOwnDailyLimitAndNeverAgainstARequest() {
        CouncilRules.Buyback box = CouncilRules.BUYBACKS.get(0);
        CouncilRules.Ledger ledger = new CouncilRules.Ledger();
        ledger.roll(3);
        for (int sold = 0; sold < box.limit(); sold++) {
            assertTrue(ledger.canBuy(box.ledgerKey(), box.limit()));
            ledger.buy(box.ledgerKey());
        }
        assertFalse(ledger.canBuy(box.ledgerKey(), box.limit()));
        for (int slot = 0; slot < CouncilRules.REQUEST_SLOTS; slot++) {
            assertTrue(ledger.canFill(slot));
        }
        ledger.roll(4);
        assertTrue(ledger.canBuy(box.ledgerKey(), box.limit()));
    }
}
