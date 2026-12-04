package dev.nc1107.packpack;

import java.util.LinkedHashMap;
import java.util.Map;
import java.util.Set;

/**
 * What one cell around an agent test player is, as pure decisions (see {@link AgentLook}): the single character the look
 * grid prints for it, and whether a block is worth naming in the look's list of notable blocks.
 * <p>
 * The cell kinds are in order of what matters to someone walking: a cell that is not loaded says so, a danger beats
 * everything else, a shut door is a way through to open, an open one is a way through as it stands (steering that read it as
 * a door clicked it shut again), a climbable cell is one to climb, and only then does a collision shape make a cell solid
 * and water make it wet.
 */
final class LookCells {
    static final char AIR = 'a';
    static final char WATER = 'w';
    static final char SOLID = 's';
    static final char DOOR = 'd';
    static final char CLIMBABLE = 'c';
    static final char DANGER = 'x';
    static final char UNLOADED = '?';

    /** Blocks that hurt whoever stands in them, besides lava, which is a fluid and comes in through {@link Probe#lava}. */
    private static final Set<String> HARMFUL = Set.of("minecraft:fire", "minecraft:soul_fire", "minecraft:magma_block", "minecraft:cactus",
            "minecraft:sweet_berry_bush", "minecraft:wither_rose", "minecraft:campfire", "minecraft:soul_campfire", "minecraft:powder_snow");
    /** Mod blocks that are part of the hull and so never worth a line of their own. */
    private static final Set<String> PLATING = Set.of("packpack_tweaks:relic_hull", "packpack_tweaks:relic_glass");
    private static final String MOD_NAMESPACE = PackPackTweaks.MOD_ID + ":";

    private LookCells() {
    }

    /** Everything the classification reads from the world for one cell. */
    record Probe(boolean loaded, String block, boolean collides, boolean water, boolean lava, boolean climbable, boolean openable, boolean open) {
    }

    static char classify(Probe cell) {
        if (!cell.loaded()) {
            return UNLOADED;
        }
        if (cell.lava() || HARMFUL.contains(cell.block())) {
            return DANGER;
        }
        if (cell.openable() && !cell.open()) {
            return DOOR;
        }
        if (cell.openable()) {
            return cell.climbable() ? CLIMBABLE : cell.water() ? WATER : AIR;
        }
        if (cell.climbable()) {
            return CLIMBABLE;
        }
        if (cell.collides()) {
            return SOLID;
        }
        return cell.water() ? WATER : AIR;
    }

    static Map<String, String> legend() {
        Map<String, String> legend = new LinkedHashMap<>();
        legend.put(String.valueOf(AIR), "air");
        legend.put(String.valueOf(WATER), "water");
        legend.put(String.valueOf(SOLID), "solid");
        legend.put(String.valueOf(DOOR), "shut door or openable");
        legend.put(String.valueOf(CLIMBABLE), "climbable");
        legend.put(String.valueOf(DANGER), "danger");
        legend.put(String.valueOf(UNLOADED), "unloaded");
        return legend;
    }

    /** A lectern, bed, seat, door, trapdoor, chest or barrel, or any block of this mod that is not the hull's plating. */
    static boolean notable(String id) {
        if (id.startsWith(MOD_NAMESPACE)) {
            return !PLATING.contains(id);
        }
        String path = id.substring(id.indexOf(':') + 1);
        return path.equals("lectern") || path.equals("barrel") || path.endsWith("bed") || path.contains("seat")
                || path.endsWith("door") || path.endsWith("chest");
    }
}
