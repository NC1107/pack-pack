package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import net.minecraft.world.entity.MobSpawnType;
import org.junit.jupiter.api.Test;

class StartSanctuaryTest {

    @Test
    void aHostileMobThatWouldSpawnAtTheDoorIsDenied() {
        assertTrue(StartSanctuary.denies(MobSpawnType.NATURAL, true, 0, 0, 6));
        assertTrue(StartSanctuary.denies(MobSpawnType.NATURAL, true, -20, 3, 0), "the escape pod is inside it");
    }

    @Test
    void theRadiusIsASphereAndItsEdgeIsInside() {
        int r = StartSanctuary.RADIUS;
        assertTrue(StartSanctuary.denies(MobSpawnType.NATURAL, true, r, 0, 0));
        assertFalse(StartSanctuary.denies(MobSpawnType.NATURAL, true, r + 1, 0, 0));
        assertFalse(StartSanctuary.denies(MobSpawnType.NATURAL, true, 0, r + 1, 0), "water high above it is not the start's");
        assertFalse(StartSanctuary.denies(MobSpawnType.NATURAL, true, r * 0.6, r * 0.6, r * 0.6), "the corner of the box is outside the sphere");
    }

    @Test
    void theRestOfTheSeaSpawnsAsItAlwaysDid() {
        assertFalse(StartSanctuary.denies(MobSpawnType.NATURAL, true, 300, 0, 0));
        assertFalse(StartSanctuary.denies(MobSpawnType.NATURAL, true, 0, 0, 120));
    }

    @Test
    void aFishOrAnAnimalIsNeverDenied() {
        assertFalse(StartSanctuary.denies(MobSpawnType.NATURAL, false, 0, 0, 5));
    }

    @Test
    void onlyTheWorldsOwnSpawningIsDenied() {
        for (MobSpawnType how : new MobSpawnType[]{MobSpawnType.NATURAL, MobSpawnType.CHUNK_GENERATION, MobSpawnType.PATROL, MobSpawnType.REINFORCEMENT}) {
            assertTrue(StartSanctuary.denies(how, true, 0, 0, 5), how.name());
        }
        for (MobSpawnType how : new MobSpawnType[]{MobSpawnType.COMMAND, MobSpawnType.SPAWN_EGG, MobSpawnType.SPAWNER,
                MobSpawnType.TRIAL_SPAWNER, MobSpawnType.DISPENSER, MobSpawnType.MOB_SUMMONED}) {
            assertFalse(StartSanctuary.denies(how, true, 0, 0, 5), how.name());
        }
    }
}
