package dev.nc1107.packpack;

import net.minecraft.core.BlockPos;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.util.RandomSource;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.entity.EntityType;
import net.minecraft.world.entity.MobSpawnType;
import net.minecraft.world.entity.SpawnPlacementTypes;
import net.minecraft.world.entity.animal.WaterAnimal;
import net.minecraft.world.level.ServerLevelAccessor;
import net.minecraft.world.level.levelgen.Heightmap;
import net.neoforged.bus.api.IEventBus;
import net.neoforged.neoforge.event.entity.RegisterSpawnPlacementsEvent;

/**
 * More Tide Fish adds its fish to the ocean biomes' spawn lists but never gives them a spawn placement, and a type
 * without one may spawn anywhere there is room for it: the lantern fish and pink starfish turned up in the first
 * dome's air (and would in a sub's cabin), fell and died. They get the rules every other fish here has: in water,
 * placed the way {@link WaterAnimal#checkSurfaceWaterAnimalSpawnRules} (with WaterAnimalMixin) places sea life.
 */
public final class UnplacedWaterLife {

    /** Tide's own fish have placements (TideSpawnConfigs); the addon's are registered under Tide's namespace. */
    private static final String NAMESPACE = "tide";
    private static final String ADDON_PREFIX = "moretidefish_";

    private UnplacedWaterLife() {
    }

    public static void register(IEventBus modBus) {
        modBus.addListener(UnplacedWaterLife::placements);
    }

    static boolean unplaced(ResourceLocation id) {
        return id.getNamespace().equals(NAMESPACE) && id.getPath().startsWith(ADDON_PREFIX);
    }

    private static void placements(RegisterSpawnPlacementsEvent event) {
        for (EntityType<?> type : BuiltInRegistries.ENTITY_TYPE) {
            if (unplaced(BuiltInRegistries.ENTITY_TYPE.getKey(type)) && DomeWaterLife.livesInWater(type.getCategory())) {
                inWater(event, type);
            }
        }
    }

    private static <T extends Entity> void inWater(RegisterSpawnPlacementsEvent event, EntityType<T> type) {
        event.register(type, SpawnPlacementTypes.IN_WATER, Heightmap.Types.MOTION_BLOCKING_NO_LEAVES, UnplacedWaterLife::seaLifeRules,
                RegisterSpawnPlacementsEvent.Operation.REPLACE);
    }

    @SuppressWarnings("unchecked")
    private static boolean seaLifeRules(EntityType<?> type, ServerLevelAccessor level, MobSpawnType how, BlockPos pos, RandomSource random) {
        return WaterAnimal.checkSurfaceWaterAnimalSpawnRules((EntityType<? extends WaterAnimal>) type, level, how, pos, random);
    }
}
