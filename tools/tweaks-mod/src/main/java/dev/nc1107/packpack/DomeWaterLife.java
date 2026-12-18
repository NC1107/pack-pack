package dev.nc1107.packpack;

import java.util.Set;
import net.minecraft.world.entity.MobCategory;
import net.minecraft.world.entity.MobSpawnType;
import net.neoforged.bus.api.SubscribeEvent;
import net.neoforged.neoforge.event.entity.living.MobSpawnEvent;

/**
 * Nothing that lives in water spawns by itself under a dome's glass. A dome is dry, so a fish that got in could only
 * fall to the street and flop until it died, which the playtest saw. A placement rule that wants water keeps most of
 * them out already, but a mod that adds a fish without one (More Tide Fish, see {@link UnplacedWaterLife}) lets it
 * spawn in any open air, and this holds for whatever the next one is.
 */
public final class DomeWaterLife {

    private static final Set<MobCategory> WATER = Set.of(MobCategory.WATER_AMBIENT, MobCategory.WATER_CREATURE,
            MobCategory.UNDERGROUND_WATER_CREATURE, MobCategory.AXOLOTLS);
    /** The ways the world puts animals in by itself; spawners, eggs, buckets and commands are somebody's decision. */
    private static final Set<MobSpawnType> BY_THEMSELVES = Set.of(MobSpawnType.NATURAL, MobSpawnType.CHUNK_GENERATION);

    private DomeWaterLife() {
    }

    static boolean livesInWater(MobCategory category) {
        return WATER.contains(category);
    }

    /** Whether the world may not put a mob of this category here by itself, by whether the spot is under a dome. */
    static boolean denies(MobCategory category, MobSpawnType how, boolean underDome) {
        return underDome && livesInWater(category) && BY_THEMSELVES.contains(how);
    }

    @SubscribeEvent
    public static void check(MobSpawnEvent.SpawnPlacementCheck event) {
        // Asking Lost Cities for the dome is the dear part, so it is left for a spawn the rule could refuse.
        if (denies(event.getEntityType().getCategory(), event.getSpawnType(), true)
                && DomeClearance.inside(event.getLevel().getLevel(), event.getPos())) {
            event.setResult(MobSpawnEvent.SpawnPlacementCheck.Result.FAIL);
        }
    }
}
