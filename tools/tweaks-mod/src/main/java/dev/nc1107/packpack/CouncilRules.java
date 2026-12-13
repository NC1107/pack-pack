package dev.nc1107.packpack;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

/**
 * What the Council's requisition terminals ask for and sell, with no game objects in it so the rotation and the prices
 * are unit tested. A terminal posts {@link #SLOTS} requests a day, drawn from the tiers of {@link #TIERS} by a hash of
 * the terminal's place and the day, so a dome keeps its own board and the same day always gives the same one.
 * Each request pays coins for up to {@link #FILLS} hand-ins; the wares are limited by the day as well.
 */
final class CouncilRules {
    static final long EPOCH_TICKS = 24_000L;
    static final int SLOTS = 4;
    static final int FILLS = 2;

    enum Kind { PLAIN, FULL_BACKTANK, VENT_CHART }

    /** A request: hand in {@code count} of {@code item}, get {@code coins} PP Coins, as often as {@link #FILLS} allows. */
    record Request(String item, int count, int coins) {
    }

    /** A ware: {@code price} coins buy {@code count} of {@code item}, {@code limit} times a day. */
    record Ware(String key, String item, int count, int price, int limit, Kind kind) {
    }

    /** Which tier each slot of the board draws from: the fish and the kelp, then the steam age's first work, then its hard goods. */
    static final int[] SLOT_TIERS = {0, 0, 1, 2};

    static final List<List<Request>> TIERS = List.of(
            List.of(new Request("minecraft:dried_kelp_block", 16, 1), new Request("minecraft:cooked_cod", 8, 1),
                    new Request("minecraft:cooked_salmon", 8, 1), new Request("minecraft:bread", 6, 1),
                    new Request("minecraft:kelp", 32, 1)),
            List.of(new Request("farmersdelight:fish_stew", 4, 3), new Request("farmersdelight:baked_cod_stew", 4, 3),
                    new Request("gtceu:tin_dust", 4, 3), new Request("minecraft:charcoal", 16, 2),
                    new Request("gtceu:sticky_resin", 4, 2)),
            List.of(new Request("gtceu:bronze_plate", 4, 4), new Request("gtceu:steel_plate", 2, 5),
                    new Request("gtceu:rubber_ingot", 4, 4), new Request("gtceu:raw_cassiterite", 8, 4),
                    new Request("gtceu:raw_galena", 8, 4), new Request("gtceu:raw_pyrite", 8, 3)));

    /**
     * Plating for the sub to grow, the seed bank's refills, a full spare tank and a chart of the nearest vent field.
     * No metal, no tool and no diamond is sold: those stay the sea's to give, and the vents' reason to be visited.
     */
    static final List<Ware> WARES = List.of(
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
            new Ware("chart", "minecraft:compass", 1, 6, 2, Kind.VENT_CHART));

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

    /** The day's requests for the terminal at {@code key}: one per slot, and no request twice on a board. */
    static List<Request> board(long key, long epoch) {
        List<Request> board = new ArrayList<>();
        for (int slot = 0; slot < SLOTS; slot++) {
            List<Request> tier = TIERS.get(SLOT_TIERS[slot]);
            int start = (int) Math.floorMod(mix(mix(key) ^ mix(epoch * 31 + slot)), (long) tier.size());
            for (int step = 0; step < tier.size(); step++) {
                Request pick = tier.get((start + step) % tier.size());
                if (!board.contains(pick)) {
                    board.add(pick);
                    break;
                }
            }
        }
        return board;
    }

    /** What one terminal has paid and sold in the day it last looked at. */
    static final class Ledger {
        long epoch = Long.MIN_VALUE;
        int[] filled = new int[SLOTS];
        final Map<String, Integer> bought = new HashMap<>();

        /** A new day wipes the day's counts; the same day keeps them. */
        void roll(long today) {
            if (today != epoch) {
                epoch = today;
                Arrays.fill(filled, 0);
                bought.clear();
            }
        }

        int bought(String key) {
            return bought.getOrDefault(key, 0);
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
