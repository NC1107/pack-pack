package dev.nc1107.packpack;

import net.minecraft.core.component.DataComponents;
import net.minecraft.world.entity.EquipmentSlot;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.component.CustomData;

/**
 * The depths, in metres, Deep Seas' diver pressure lets a player stand in water at: what the diver pressure mixin
 * enforces for the pack's diving suits and what the agent rescue stays clear of. The copper suit holds the 200 m
 * floor; a copper helmet with the steel lining ({@link #STEEL_LINING}) holds every vent field's chamber too.
 */
public final class SuitRating {
    public static final int DEPTH_METRES = WorldLayers.SUIT_DEPTH_METRES;
    /** The steel-lined suit: past the ravine floors (about 398 m at the eyes), and rated with the relic hull, a band's depth plus 50. */
    public static final int STEEL_DEPTH_METRES = WorldLayers.STEEL_SUIT_DEPTH_METRES;
    /** Deep Seas' own limit for a player without the full copper suit ({@code DiverPressure.onPlayerTick}); past it they take pressure damage. */
    public static final int UNSUITED_DEPTH_METRES = WorldLayers.UNSUITED_DEPTH_METRES;
    /** The flag in a helmet's custom data that the recipe in steel_suit.js sets, which is all the lining is. */
    public static final String STEEL_LINING = "packpack_steel_lined";

    /**
     * Deep Seas sends a "Too deep. Everything is closing in." thought at 90 percent of the limit, which for the pack's 220 m suit is
     * 198 m, the depth of the plain a diver walks on; this share puts it a few metres under the rating instead, where it warns of
     * the crush that is coming and not of the sea floor.
     */
    public static final double THOUGHT_SHARE = 0.97;
    /** What a player's eyes are above their feet, which Deep Seas measures the depth at. */
    public static final double EYE_HEIGHT = 1.62;

    private static Player measured;

    private SuitRating() {
    }

    public static int metres(boolean suited) {
        return suited ? DEPTH_METRES : UNSUITED_DEPTH_METRES;
    }

    /** The depth a player in a whole copper suit holds: the helmet's lining decides. */
    public static int metres(boolean suited, ItemStack helmet) {
        return suited && steelLined(helmet) ? STEEL_DEPTH_METRES : metres(suited);
    }

    /** The depth, in metres at the eyes, from which a player held to {@code limit} is sent the thought. */
    public static double thoughtDepth(int limit) {
        return limit * THOUGHT_SHARE;
    }

    public static boolean steelLined(ItemStack helmet) {
        return helmet.getOrDefault(DataComponents.CUSTOM_DATA, CustomData.EMPTY).contains(STEEL_LINING);
    }

    /** Set by the mixin at the top of Deep Seas' per-player check, so the depth constant it swaps knows whose suit it is for. */
    public static void measuring(Player player) {
        measured = player;
    }

    /** The limit for the suit the player being measured wears, which Deep Seas only applies to a whole copper suit. */
    public static int suitLimit() {
        Player player = measured;
        return player != null && steelLined(player.getItemBySlot(EquipmentSlot.HEAD)) ? STEEL_DEPTH_METRES : DEPTH_METRES;
    }
}
