package dev.nc1107.packpack;

import net.minecraft.core.BlockPos;
import net.minecraft.world.level.LevelAccessor;
import net.minecraft.world.level.chunk.ChunkAccess;
import net.minecraft.world.level.chunk.LevelChunkSection;
import net.neoforged.bus.api.SubscribeEvent;
import net.neoforged.fml.common.EventBusSubscriber;
import net.neoforged.neoforge.event.level.ChunkEvent;
import net.neoforged.neoforge.event.server.ServerStoppingEvent;

import java.util.HashMap;
import java.util.Map;

/**
 * Keeps a {@link BatteryRegistry} per level. A battery has no block entity, so it enters the registry
 * when it is placed or moved aboard a ship and when its chunk loads, and leaves it when it is removed
 * or its chunk unloads.
 */
@EventBusSubscriber(modid = PackPackTweaks.MOD_ID)
final class BatteryTracking {
    private static final Map<LevelAccessor, BatteryRegistry> REGISTRIES = new HashMap<>();

    private BatteryTracking() {
    }

    static BatteryRegistry of(LevelAccessor level) {
        return REGISTRIES.computeIfAbsent(level, l -> new BatteryRegistry());
    }

    @SubscribeEvent
    public static void onChunkLoad(ChunkEvent.Load event) {
        LevelAccessor level = event.getLevel();
        if (level.isClientSide()) {
            return;
        }
        ChunkAccess chunk = event.getChunk();
        BatteryRegistry registry = of(level);
        registry.removeChunk(chunk.getPos().x, chunk.getPos().z);
        LevelChunkSection[] sections = chunk.getSections();
        for (int i = 0; i < sections.length; i++) {
            LevelChunkSection section = sections[i];
            // maybeHas reads the section's palette, so a section with no battery in it costs nothing.
            if (section.hasOnlyAir() || !section.maybeHas(state -> state.is(RelicSystems.BATTERY.get()))) {
                continue;
            }
            int baseY = chunk.getSectionYFromSectionIndex(i) << 4;
            for (int x = 0; x < 16; x++) {
                for (int y = 0; y < 16; y++) {
                    for (int z = 0; z < 16; z++) {
                        if (section.getBlockState(x, y, z).is(RelicSystems.BATTERY.get())) {
                            registry.add(new BlockPos(chunk.getPos().getMinBlockX() + x, baseY + y, chunk.getPos().getMinBlockZ() + z));
                        }
                    }
                }
            }
        }
    }

    @SubscribeEvent
    public static void onChunkUnload(ChunkEvent.Unload event) {
        if (!event.getLevel().isClientSide()) {
            of(event.getLevel()).removeChunk(event.getChunk().getPos().x, event.getChunk().getPos().z);
        }
    }

    @SubscribeEvent
    public static void onServerStopping(ServerStoppingEvent event) {
        REGISTRIES.clear();
    }
}
