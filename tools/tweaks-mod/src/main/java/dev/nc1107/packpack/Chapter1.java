package dev.nc1107.packpack;

import net.minecraft.advancements.AdvancementHolder;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.server.level.ServerPlayer;

/**
 * The chapter 1 milestones our blocks reach, as advancements in the pack's worldgen datapack
 * (tools/build_worldgen.py) so the chapter's quests can wait on them. Each has a single
 * "done" criterion with the impossible trigger, completed from here.
 */
public final class Chapter1 {
    static final String LAUNCH = "packpack:chapter1/launch";
    static final String DOME = "packpack:chapter1/dome";
    static final String HELMSMAN = "packpack:chapter1/helmsman";
    static final String VOYAGE = "packpack:chapter1/voyage";
    static final String DOCK = "packpack:chapter1/dock";
    private static final String CRITERION = "done";

    private Chapter1() {
    }

    static boolean reached(ServerPlayer player, String id) {
        AdvancementHolder advancement = player.server.getAdvancements().get(ResourceLocation.parse(id));
        return advancement != null && player.getAdvancements().getOrStartProgress(advancement).isDone();
    }

    static void award(ServerPlayer player, String id) {
        AdvancementHolder advancement = player.server.getAdvancements().get(ResourceLocation.parse(id));
        if (advancement != null) {
            player.getAdvancements().award(advancement, CRITERION);
        }
    }
}
