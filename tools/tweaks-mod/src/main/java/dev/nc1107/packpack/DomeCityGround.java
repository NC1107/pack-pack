package dev.nc1107.packpack;

import dev.nc1107.packpack.DomeCity.Canvas;
import dev.nc1107.packpack.DomeCity.Painter;
import dev.nc1107.packpack.DomeCity.Plan;

/**
 * The ground of the first dome's city and its light. Lost Cities left its own streets, lawns and sunken lots, some of
 * them cellars a dozen blocks deep, so the ground is laid again from under the deepest cellar to the street, and
 * everything over the street inside the glass is cleared before the city's pieces go up.
 */
final class DomeCityGround {

    /** Invisible light over open ground: no daylight gets under the sea, and dark patches read as unfinished. */
    static final int LIGHT_SPACING = 5;
    /** Over roofs a player may stand on, a light this high is out of reach of their head. */
    static final int ROOF_LIGHT_HEIGHT = 4;
    /** Over the streets the light hangs lower, so the ground between the grid's points is not left dim. */
    static final int STREET_LIGHT_HEIGHT = 3;
    static final String OPEN_LIGHT = "minecraft:light[level=15]";

    private DomeCityGround() {
    }

    static void draw(Plan plan, Painter g) {
        Canvas canvas = g.canvas;
        for (int x = canvas.x0; x < canvas.x0 + canvas.sizeX; x++) {
            for (int z = canvas.z0; z < canvas.z0 + canvas.sizeZ; z++) {
                int p = plan.frame.p(x, z);
                int q = plan.frame.q(x, z);
                if (Math.hypot(p, q) > plan.radius) {
                    continue;
                }
                String kind = plan.groundAt(p, q);
                for (int y = plan.street - DomeCity.GROUND_DEPTH; y <= top(plan); y++) {
                    canvas.set(x, y, z, layer(plan, kind, p, y, q));
                }
            }
        }
    }

    private static int top(Plan plan) {
        return plan.site.cy() + (int) Math.ceil(plan.radius);
    }

    /** What this pass puts in a cell of the world, or null where it puts nothing: the same as {@link #draw}, one cell. */
    static String at(Plan plan, int x, int y, int z) {
        int p = plan.frame.p(x, z);
        int q = plan.frame.q(x, z);
        if (Math.hypot(p, q) > plan.radius || y < plan.street - DomeCity.GROUND_DEPTH || y > top(plan)) {
            return null;
        }
        return layer(plan, plan.groundAt(p, q), p, y, q);
    }

    private static String layer(Plan plan, String kind, int p, int y, int q) {
        if (kind == null && y >= plan.street - 1 && y <= plan.street && DomeCityTerraces.canal(plan, p, q)) {
            return DomeCityTerraces.canalLayer(p, q, plan.street - y);
        }
        if (y < plan.street) {
            return y >= plan.street - 3 && isSoil(kind) ? "minecraft:dirt" : "minecraft:stone";
        }
        if (y == plan.street && kind == null && DomeCityTerraces.besideCanal(plan, p, q) && !DomeCityTerraces.canal(plan, p, q)) {
            return "minecraft:stone_bricks";
        }
        return y == plan.street ? surface(plan, kind, p, q) : "minecraft:air";
    }

    static boolean isSoil(String kind) {
        return kind == null || kind.equals("verge");
    }

    /** A cheap, stable noise of a cell, so wear and patterns do not repeat in rows. */
    static int hash(int p, int q, int salt) {
        int h = p * 73856093 ^ q * 19349663 ^ salt * 83492791;
        h ^= h >>> 13;
        h *= 0x5bd1e995;
        h ^= h >>> 15;
        return h & 0x7fffffff;
    }

    static String surface(Plan plan, String kind, int p, int q) {
        int h = hash(p, q, 1) % 100;
        if (kind == null || kind.equals("verge")) {
            return "minecraft:grass_block";
        }
        return switch (kind) {
            case "walk" -> h < 8 ? "minecraft:cracked_stone_bricks" : h < 14 ? "minecraft:mossy_stone_bricks" : "minecraft:stone_bricks";
            case "road" -> h < 10 ? "minecraft:andesite" : h < 13 ? "minecraft:tuff" : "minecraft:polished_andesite";
            case "way" -> {
                int across = Math.abs(q - plan.doorQ);
                if (across == 2) {
                    yield "minecraft:dark_prismarine";
                }
                if (across == 0 && Math.floorMod(p, 4) == 0) {
                    yield "minecraft:prismarine_bricks";
                }
                yield h < 7 ? "minecraft:polished_diorite" : "minecraft:calcite";
            }
            case "plaza" -> {
                int ring = Math.max(Math.abs(p), Math.abs(q));
                if (ring % 6 == 0 && ring > 9) {
                    yield "minecraft:dark_prismarine";
                }
                yield h < 12 ? "minecraft:polished_diorite" : h < 16 ? "minecraft:diorite" : "minecraft:calcite";
            }
            case "forecourt" -> {
                int along = p - plan.mouthP();
                int across = Math.abs(q - plan.doorQ);
                if (across == 6 || along == -6) {
                    yield "minecraft:dark_prismarine";
                }
                yield (Math.floorMod(along, 2) + Math.floorMod(across, 2)) % 2 == 0 ? "minecraft:polished_deepslate" : "minecraft:smooth_stone";
            }
            default -> "minecraft:stone_bricks";
        };
    }

    /**
     * Invisible light a few blocks over whatever stands highest in a column, on a grid, the way Lost Cities lit its
     * domes: open ground and roofs are lit evenly, the lamps give the warm spots.
     */
    static void light(Plan plan, Painter g) {
        Canvas canvas = g.canvas;
        for (int x = canvas.x0; x < canvas.x0 + canvas.sizeX; x++) {
            for (int z = canvas.z0; z < canvas.z0 + canvas.sizeZ; z++) {
                int p = plan.frame.p(x, z);
                int q = plan.frame.q(x, z);
                if (Math.floorMod(p, LIGHT_SPACING) != 0 || Math.floorMod(q, LIGHT_SPACING) != 0) {
                    continue;
                }
                int y = canvas.y0 + canvas.sizeY - 1;
                // Cells past the glass are not the city's (null), so the search starts under the glass, not at the top.
                while (y >= plan.street && !solid(canvas.get(x, y, z))) {
                    y--;
                }
                if (y < plan.street) {
                    continue;
                }
                int at = y + (y == plan.street ? STREET_LIGHT_HEIGHT : ROOF_LIGHT_HEIGHT);
                if ("minecraft:air".equals(canvas.get(x, at, z)) && "minecraft:air".equals(canvas.get(x, at + 1, z))) {
                    canvas.set(x, at, z, OPEN_LIGHT);
                }
            }
        }
    }

    private static boolean solid(String state) {
        return state != null && !"minecraft:air".equals(state);
    }
}
