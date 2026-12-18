package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import net.minecraft.resources.ResourceLocation;
import net.minecraft.world.entity.MobCategory;
import net.minecraft.world.entity.MobSpawnType;
import org.junit.jupiter.api.Test;

class DomeWaterLifeTest {

    @Test
    void noFishSpawnsByItselfUnderADome() {
        for (MobCategory water : new MobCategory[]{MobCategory.WATER_AMBIENT, MobCategory.WATER_CREATURE,
                MobCategory.UNDERGROUND_WATER_CREATURE, MobCategory.AXOLOTLS}) {
            assertTrue(DomeWaterLife.denies(water, MobSpawnType.NATURAL, true), water.name());
            assertTrue(DomeWaterLife.denies(water, MobSpawnType.CHUNK_GENERATION, true), water.name());
        }
    }

    @Test
    void theSeaOutsideTheGlassSpawnsAsItAlwaysDid() {
        assertFalse(DomeWaterLife.denies(MobCategory.WATER_AMBIENT, MobSpawnType.NATURAL, false));
        assertFalse(DomeWaterLife.denies(MobCategory.WATER_CREATURE, MobSpawnType.NATURAL, false));
    }

    @Test
    void whatLivesOnLandOrIsHostileIsNotThisRulesBusiness() {
        assertFalse(DomeWaterLife.denies(MobCategory.CREATURE, MobSpawnType.NATURAL, true));
        assertFalse(DomeWaterLife.denies(MobCategory.AMBIENT, MobSpawnType.NATURAL, true));
        assertFalse(DomeWaterLife.denies(MobCategory.MONSTER, MobSpawnType.NATURAL, true), "In Control keeps monsters out of spheres");
    }

    @Test
    void aFishSomebodyPutsInTheDomeIsTheirDecision() {
        for (MobSpawnType how : new MobSpawnType[]{MobSpawnType.SPAWN_EGG, MobSpawnType.BUCKET, MobSpawnType.COMMAND, MobSpawnType.SPAWNER,
                MobSpawnType.BREEDING}) {
            assertFalse(DomeWaterLife.denies(MobCategory.WATER_AMBIENT, how, true), how.name());
        }
    }

    @Test
    void onlyMoreTideFishsOwnFishGetAPlacement() {
        assertTrue(UnplacedWaterLife.unplaced(ResourceLocation.parse("tide:moretidefish_lantern_fish")));
        assertTrue(UnplacedWaterLife.unplaced(ResourceLocation.parse("tide:moretidefish_pink_starfish")));
        assertFalse(UnplacedWaterLife.unplaced(ResourceLocation.parse("tide:angelfish")), "Tide places its own fish");
        assertFalse(UnplacedWaterLife.unplaced(ResourceLocation.parse("moretidefish:pink_starfish_item")), "a thrown item, not a fish");
        assertFalse(UnplacedWaterLife.unplaced(ResourceLocation.parse("minecraft:cod")));
    }
}
