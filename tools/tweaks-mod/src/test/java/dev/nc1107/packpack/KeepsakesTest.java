package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import net.minecraft.resources.ResourceLocation;
import org.junit.jupiter.api.Test;

class KeepsakesTest {
    private static ResourceLocation ours(String path) {
        return ResourceLocation.fromNamespaceAndPath(PackPackTweaks.MOD_ID, path);
    }

    @Test
    void theOneOfAKindPartsAreKept() {
        for (String part : new String[]{"relic_thruster", "relic_battery", "relic_computer", "relic_helm", "relic_shaft_seal", "council_keycard"}) {
            assertTrue(Keepsakes.isKeepsake(ours(part)), part);
        }
    }

    @Test
    void thingsThatCanBeMadeAgainAreLeftToDespawn() {
        assertFalse(Keepsakes.isKeepsake(ours("relic_hull")));
        assertFalse(Keepsakes.isKeepsake(ours("relic_power_cell")));
        assertFalse(Keepsakes.isKeepsake(ours("pp_coin")));
        assertFalse(Keepsakes.isKeepsake(ResourceLocation.withDefaultNamespace("relic_thruster")));
    }
}
