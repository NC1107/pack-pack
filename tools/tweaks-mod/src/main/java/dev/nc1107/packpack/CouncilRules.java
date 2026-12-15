package dev.nc1107.packpack;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

/**
 * What the Council's requisition terminals ask for and sell, with no game objects in it so the rotation and the prices
 * are unit tested. A terminal posts {@link #SLOTS} requests, drawn from the tiers of {@link #TIERS} by a hash of
 * the terminal's place and the day, so a dome keeps its own board and the same day always gives the same one. A request
 * stays up for {@link #HOLD_DAYS} days, each slot turning over on a day of its own, so goods that take a while to make
 * are still wanted when they are ready. Each request pays coins for up to {@link #FILLS} hand-ins a day; the wares are
 * limited by the day as well.
 * <p>
 * Every request pays {@link #UNITS_PER_COIN} units of {@link #VALUES} to the coin, give or take what rounding to whole
 * coins costs, and no ware or villager sells an item for less than the board pays for it, so no loop of buying and
 * handing in makes coins. A ware names the advancement that proves the tier it belongs to, and the GregTech part it
 * asks for besides coins is never of a higher tier than that.
 */
final class CouncilRules {
    static final long EPOCH_TICKS = 24_000L;
    static final int SLOTS = 4;
    static final int FILLS = 2;
    static final int HOLD_DAYS = 3;
    static final int UNITS_PER_COIN = 80;

    static final String DOME = "packpack:chapter1/dome";
    static final String STEAM = "packpack:council/steam";
    static final String LV = "packpack:council/lv";
    static final String MV = "packpack:council/mv";
    /** The tiers' advancements, lowest first: a ware is open to a player who has the one it names. */
    static final List<String> PROOFS = List.of(DOME, STEAM, LV, MV);

    enum Kind { PLAIN, FULL_BACKTANK, VENT_CHART, DEEP_TANK_I, DEEP_TANK_II, SONAR, KEEL, BAG_STEAM, BAG_LV, BAG_MV }

    /** A request: hand in {@code count} of {@code item}, get {@code coins} PP Coins, as often as {@link #FILLS} allows. */
    record Request(String item, int count, int coins) {
    }

    /** A GregTech part a ware asks for besides its coins. */
    record Part(String item, int count) {
    }

    /** What the merchant menu's pay slot takes of an offer: one stack of coins. */
    static final int COIN_SLOT_MAX = 64;

    static int slotCoins(int price) {
        return Math.min(price, COIN_SLOT_MAX);
    }

    /** The coins of a price above one stack, taken from the buyer's pockets besides the stack in the slot. */
    static int surcharge(int price) {
        return price - slotCoins(price);
    }

    /**
     * A ware: {@code price} coins (and the {@code part}, if any) buy {@code count} of {@code item}, {@code limit} times a
     * day, to a player who has the advancement {@code needs}.
     */
    record Ware(String key, String item, int count, int price, int limit, Kind kind, String needs, Part part) {
        Ware(String key, String item, int count, int price, int limit, Kind kind) {
            this(key, item, count, price, limit, kind, DOME, null);
        }
    }

    /** What a thing is worth, in units of effort where a kelp plant is one: the board pays by it. */
    static final Map<String, Integer> VALUES = Map.ofEntries(
            Map.entry("minecraft:kelp", 1), Map.entry("minecraft:dried_kelp_block", 10), Map.entry("minecraft:cooked_cod", 15),
            Map.entry("minecraft:cooked_salmon", 15), Map.entry("minecraft:bread", 10),
            Map.entry("farmersdelight:fish_stew", 50), Map.entry("farmersdelight:baked_cod_stew", 50),
            Map.entry("minecraft:charcoal", 6), Map.entry("gtceu:sticky_resin", 30), Map.entry("gtceu:tin_dust", 80),
            Map.entry("gtceu:raw_cassiterite", 60), Map.entry("gtceu:raw_galena", 60), Map.entry("gtceu:raw_pyrite", 40),
            Map.entry("gtceu:bronze_plate", 120), Map.entry("gtceu:steel_plate", 160), Map.entry("gtceu:rubber_ingot", 90),
            Map.entry("oceansdelight:kelp_encrusted_cod", 60), Map.entry("farmersdelight:ratatouille", 60),
            Map.entry("minecraft:ink_sac", 20), Map.entry("gtceu:bronze_rod", 60), Map.entry("minecraft:book", 45));

    /** Which tier each slot of the board draws from: the fish and the kelp, then the steam age's first work, then its hard goods. */
    static final int[] SLOT_TIERS = {0, 0, 1, 2};

    static final List<List<Request>> TIERS = List.of(
            List.of(new Request("minecraft:dried_kelp_block", 16, 2), new Request("minecraft:cooked_cod", 8, 2),
                    new Request("minecraft:cooked_salmon", 8, 2), new Request("minecraft:bread", 6, 1),
                    new Request("minecraft:kelp", 64, 1)),
            List.of(new Request("farmersdelight:fish_stew", 4, 3), new Request("farmersdelight:baked_cod_stew", 4, 3),
                    new Request("gtceu:tin_dust", 4, 4), new Request("minecraft:charcoal", 16, 1),
                    new Request("gtceu:sticky_resin", 4, 2)),
            List.of(new Request("gtceu:bronze_plate", 4, 6), new Request("gtceu:steel_plate", 2, 4),
                    new Request("gtceu:rubber_ingot", 4, 5), new Request("gtceu:raw_cassiterite", 8, 6),
                    new Request("gtceu:raw_galena", 8, 6), new Request("gtceu:raw_pyrite", 8, 4)));

    /** Chapter 1 ends at LV, so the MV bag stays off the terminal's list until chapter 2 turns this on. */
    static final boolean MV_WARES_LISTED = false;

    /**
     * Plating for the sub to grow, the seed bank's refills, a full spare tank and a chart of the nearest vent field, then
     * the fabricator's work, which takes a GregTech part of the tier it needs as well as coins: a sonar for the helm's
     * readout, tanks that hold more, a keel to lay when the sub is lost, and the supply bags of each tier.
     * No metal, no tool and no diamond is sold: those stay the sea's to give, and the vents' reason to be visited.
     */
    private static final List<Ware> ALL_WARES = List.of(
            new Ware("hull", "packpack_tweaks:relic_hull", 8, 2, 4, Kind.PLAIN),
            new Ware("glass", "packpack_tweaks:relic_glass", 4, 2, 4, Kind.PLAIN),
            new Ware("door", "packpack_tweaks:relic_door", 1, 3, 2, Kind.PLAIN),
            new Ware("plate", "packpack_tweaks:council_plate", 1, 6, 2, Kind.PLAIN),
            new Ware("wheat", "minecraft:wheat_seeds", 8, 1, 4, Kind.PLAIN),
            new Ware("potato", "minecraft:potato", 4, 1, 4, Kind.PLAIN),
            new Ware("cabbage", "farmersdelight:cabbage_seeds", 4, 1, 4, Kind.PLAIN),
            new Ware("tomato", "farmersdelight:tomato_seeds", 4, 1, 4, Kind.PLAIN),
            new Ware("rice", "farmersdelight:rice", 4, 1, 4, Kind.PLAIN),
            new Ware("tank", "create:copper_backtank", 1, 10, 1, Kind.FULL_BACKTANK),
            new Ware("chart", "minecraft:compass", 1, 6, 2, Kind.VENT_CHART),
            new Ware("sonar", "packpack_tweaks:sonar_module", 1, 50, 1, Kind.SONAR, STEAM, new Part("gtceu:vacuum_tube", 2)),
            new Ware("deep", "create:copper_backtank", 1, 80, 1, Kind.DEEP_TANK_I, STEAM, new Part("gtceu:steel_plate", 4)),
            new Ware("deeper", "create:copper_backtank", 1, 200, 1, Kind.DEEP_TANK_II, LV, new Part("gtceu:basic_electronic_circuit", 4)),
            new Ware("keel", "minecraft:compass", 1, 150, 1, Kind.KEEL, STEAM, new Part("gtceu:steel_plate", 8)),
            new Ware("searchlight", "packpack_tweaks:hull_searchlight", 1, 40, 2, Kind.PLAIN, STEAM, new Part("gtceu:vacuum_tube", 1)),
            new Ware("winch", "packpack_tweaks:cargo_winch", 1, 90, 1, Kind.PLAIN, LV, new Part("gtceu:basic_electronic_circuit", 2)),
            new Ware("bag_steam", "packpack_tweaks:supply_bag_steam", 1, 25, 2, Kind.BAG_STEAM, STEAM, null),
            new Ware("bag_lv", "packpack_tweaks:supply_bag_lv", 1, 60, 2, Kind.BAG_LV, LV, null),
            new Ware("bag_mv", "packpack_tweaks:supply_bag_mv", 1, 140, 1, Kind.BAG_MV, MV, null));

    /** What a terminal lists: every ware, but the MV bag while {@link #MV_WARES_LISTED} is off. */
    static final List<Ware> WARES = ALL_WARES.stream().filter(w -> MV_WARES_LISTED || w.kind() != Kind.BAG_MV).toList();

    /**
     * Something the terminal buys outside the day's requests: {@code count} of {@code item} for {@code coins}, up to
     * {@code limit} times a day by the same player, counted under {@code sell_<key>} in the allowance. These are goods that
     * can only be found, so the price is not a rate of effort and no ware sells them.
     */
    record Buyback(String key, String item, int count, int coins, int limit) {
        String ledgerKey() {
            return "sell_" + key;
        }
    }

    /** A wreck's black box: found in wreck chests only, never made, sold or fished up. */
    static final List<Buyback> BUYBACKS = List.of(new Buyback("black_box", "packpack_tweaks:black_box", 1, 12, 6));

    private CouncilRules() {
    }

    static long epoch(long gameTime, long shift) {
        return Math.floorDiv(gameTime, EPOCH_TICKS) + shift;
    }

    static long mix(long z) {
        z = (z ^ (z >>> 30)) * 0xBF58476D1CE4E5B9L;
        z = (z ^ (z >>> 27)) * 0x94D049BB133111EBL;
        return z ^ (z >>> 31);
    }

    /**
     * The requests up for the terminal at {@code key} on {@code epoch}: one per slot, and no request twice on a board.
     * A slot keeps its request for {@link #HOLD_DAYS} days and turns it over on a day of its own, so the four do not
     * change together. Slots that draw from one tier take every other request of it, so they never meet.
     */
    static List<Request> board(long key, long epoch) {
        List<Request> board = new ArrayList<>();
        for (int slot = 0; slot < SLOTS; slot++) {
            List<Request> tier = TIERS.get(SLOT_TIERS[slot]);
            int lanes = 0;
            int lane = 0;
            for (int other = 0; other < SLOTS; other++) {
                if (SLOT_TIERS[other] == SLOT_TIERS[slot]) {
                    lane += other < slot ? 1 : 0;
                    lanes++;
                }
            }
            List<Request> pool = new ArrayList<>();
            for (int i = lane; i < tier.size(); i += lanes) {
                pool.add(tier.get(i));
            }
            long phase = Math.floorMod(mix(key * 31 + slot), (long) HOLD_DAYS);
            long posted = Math.floorDiv(epoch + phase, HOLD_DAYS);
            board.add(pool.get((int) Math.floorMod(mix(mix(key) ^ mix(posted * 31 + slot)), (long) pool.size())));
        }
        return board;
    }

    /** Whether a player with these advancements may buy the ware. */
    static boolean open(Ware ware, java.util.Set<String> proven) {
        return proven.contains(ware.needs());
    }

    /** The requests a terminal posts: the board's slots, then the one its dome's specialty wants. */
    static final int REQUEST_SLOTS = SLOTS + 1;

    /**
     * The requests up at the terminal under {@code terminal} on {@code epoch}: the core board and, last, what the dome's
     * specialty ({@link CouncilSpecialties}) pays more for. The same for everyone who comes to the dome.
     */
    static List<Request> requests(long terminal, long epoch) {
        List<Request> requests = new ArrayList<>(board(terminal, epoch));
        requests.add(CouncilSpecialties.at(terminal).wanted());
        return requests;
    }

    /** The wares the terminal under {@code terminal} sells, whoever buys: every dome's, then its specialty's own. */
    static List<Ware> waresAt(long terminal) {
        List<Ware> wares = new ArrayList<>(WARES);
        wares.addAll(CouncilSpecialties.at(terminal).wares());
        return wares;
    }

    /**
     * What one player has paid and sold at one terminal in the day it last looked at: the requests are counted by their
     * place on the board and the wares by their key, so a terminal with other requests or other wares needs no other shape.
     */
    static final class Ledger {
        long epoch = Long.MIN_VALUE;
        private final Map<Integer, Integer> filled = new HashMap<>();
        final Map<String, Integer> bought = new HashMap<>();

        /** A new day wipes the day's counts; the same day keeps them. */
        void roll(long today) {
            if (today != epoch) {
                epoch = today;
                filled.clear();
                bought.clear();
            }
        }

        int filled(int slot) {
            return filled.getOrDefault(slot, 0);
        }

        void fill(int slot) {
            filled.merge(slot, 1, Integer::sum);
        }

        int bought(String key) {
            return bought.getOrDefault(key, 0);
        }

        void buy(String key) {
            bought.merge(key, 1, Integer::sum);
        }

        boolean canFill(int slot) {
            return filled(slot) < FILLS;
        }

        boolean canBuy(Ware ware) {
            return canBuy(ware.key(), ware.limit());
        }

        boolean canBuy(String key, int limit) {
            return bought(key) < limit;
        }

        boolean untouched() {
            return filled.isEmpty() && bought.isEmpty();
        }

        Map<Integer, Integer> filledCounts() {
            return Map.copyOf(filled);
        }

        void restore(long day, Map<Integer, Integer> counts, Map<String, Integer> sold) {
            epoch = day;
            filled.putAll(counts);
            bought.putAll(sold);
        }
    }

    /** Trades a village's villagers offer in place of the ones of the land: coins for the sea's goods and the dome's own. */
    record Trade(String give, int giveCount, String get, int getCount, int maxUses, int xp) {
    }

    static final String COIN = "packpack_tweaks:pp_coin";

    private static Trade buys(String item, int count, int coins) {
        return new Trade(item, count, COIN, coins, 8, 4);
    }

    private static Trade sells(String item, int count, int coins) {
        return new Trade(COIN, coins, item, count, 8, 4);
    }

    /** Level 1 and 2 trades by profession name; any profession not in the map takes {@link #OTHER_TRADES}. */
    static final Map<String, List<List<Trade>>> VILLAGER_TRADES = Map.of(
            "fisherman", List.of(
                    List.of(buys("minecraft:cod", 6, 1), buys("minecraft:salmon", 6, 1), sells("minecraft:fishing_rod", 1, 2)),
                    List.of(buys("minecraft:dried_kelp_block", 8, 1), sells("minecraft:cooked_salmon", 4, 1))),
            "farmer", List.of(
                    List.of(buys("minecraft:wheat", 16, 1), buys("minecraft:potato", 12, 1), sells("minecraft:bread", 6, 1)),
                    List.of(sells("minecraft:wheat_seeds", 8, 1), sells("farmersdelight:tomato_seeds", 4, 1))),
            "toolsmith", List.of(
                    List.of(sells("minecraft:stone_pickaxe", 1, 1), sells("minecraft:stone_axe", 1, 1), sells("minecraft:stone_shovel", 1, 1)),
                    List.of(sells("minecraft:stone_hoe", 1, 1), buys("minecraft:dried_kelp_block", 8, 1))),
            "weaponsmith", List.of(
                    List.of(sells("minecraft:stone_sword", 1, 1), sells("minecraft:arrow", 16, 1)),
                    List.of(sells("minecraft:bow", 1, 2), buys("minecraft:dried_kelp_block", 8, 1))));

    static final List<List<Trade>> OTHER_TRADES = List.of(
            List.of(buys("minecraft:dried_kelp_block", 8, 1), sells("minecraft:wheat_seeds", 8, 1)),
            List.of(buys("minecraft:cooked_cod", 6, 1), sells("minecraft:bread", 6, 1)));
}
