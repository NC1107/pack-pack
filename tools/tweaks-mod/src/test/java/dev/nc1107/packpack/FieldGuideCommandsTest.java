package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import net.minecraft.resources.ResourceLocation;
import org.junit.jupiter.api.Test;

class FieldGuideCommandsTest {

    @Test
    void theDumpKeepsFishAndFoodTagsOnly() {
        assertTrue(FieldGuideCommands.guideTag(ResourceLocation.parse("minecraft:fishes")));
        assertTrue(FieldGuideCommands.guideTag(ResourceLocation.parse("hybrid_aquatic:small_fish")));
        assertTrue(FieldGuideCommands.guideTag(ResourceLocation.parse("c:foods/cooked_fish")));
        assertFalse(FieldGuideCommands.guideTag(ResourceLocation.parse("minecraft:planks")));
        assertFalse(FieldGuideCommands.guideTag(ResourceLocation.parse("c:tools/knife")));
    }
}
