package dev.nc1107.packpack;

import net.minecraft.core.registries.Registries;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.tags.TagKey;
import net.minecraft.world.level.block.Block;
import net.neoforged.bus.api.SubscribeEvent;
import net.neoforged.fml.common.EventBusSubscriber;
import net.neoforged.neoforge.event.entity.player.PlayerEvent;

/**
 * Parts of the start sub that another mod made and that no chapter 1 recipe can make again (the typewriter that drives
 * her, the sonar, the ballast vent, the pump controller, the seat), and the command unit, which carries the depth she
 * was set to. A bare hand breaks them like the relic blocks: nothing needs a tool to give them back. The generated
 * datapack's loot tables for them (tools/build_worldgen.py, from the same tag) drop each one whole, however it broke.
 */
@EventBusSubscriber(modid = PackPackTweaks.MOD_ID)
public final class KeptBlocks {
    public static final TagKey<Block> TAG = TagKey.create(Registries.BLOCK, ResourceLocation.fromNamespaceAndPath(PackPackTweaks.MOD_ID, "kept_blocks"));

    /** Blocks that give themselves to a bare hand with the loot table their own mod wrote: the hand pump's backtank keeps its air that way. */
    public static final TagKey<Block> HAND_HARVESTABLE =
            TagKey.create(Registries.BLOCK, ResourceLocation.fromNamespaceAndPath(PackPackTweaks.MOD_ID, "hand_harvestable"));

    private KeptBlocks() {
    }

    @SubscribeEvent
    public static void harvest(PlayerEvent.HarvestCheck event) {
        if (event.getTargetBlock().is(TAG) || event.getTargetBlock().is(HAND_HARVESTABLE)) {
            event.setCanHarvest(true);
        }
    }
}
