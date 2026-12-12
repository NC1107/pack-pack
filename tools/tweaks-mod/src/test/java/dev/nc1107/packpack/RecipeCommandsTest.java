package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;

import com.google.gson.JsonArray;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import java.util.List;
import org.junit.jupiter.api.Test;

class RecipeCommandsTest {

    private static JsonObject parse(String json) {
        return JsonParser.parseString(json).getAsJsonObject();
    }

    @Test
    void createResultsKeepTheirChances() {
        JsonArray results = RecipeCommands.results(parse(
                "{\"type\":\"create:splashing\",\"results\":[{\"id\":\"minecraft:iron_nugget\",\"count\":1,\"chance\":0.5},"
                        + "{\"id\":\"minecraft:clay_ball\"}]}"));
        assertEquals(2, results.size());
        assertEquals("minecraft:iron_nugget", results.get(0).getAsJsonObject().get("item").getAsString());
        assertEquals(0.5, results.get(0).getAsJsonObject().get("chance").getAsDouble());
        assertEquals(1, results.get(1).getAsJsonObject().get("count").getAsInt());
        assertFalse(results.get(1).getAsJsonObject().has("chance"));
    }

    @Test
    void aSingleResultMayBeAnObjectAnOldItemKeyOrAString() {
        assertEquals("minecraft:stone", RecipeCommands.results(parse("{\"result\":{\"id\":\"minecraft:stone\",\"count\":4}}"))
                .get(0).getAsJsonObject().get("item").getAsString());
        assertEquals("minecraft:stone", RecipeCommands.results(parse("{\"result\":{\"item\":\"minecraft:stone\"}}"))
                .get(0).getAsJsonObject().get("item").getAsString());
        assertEquals("minecraft:stone", RecipeCommands.results(parse("{\"result\":\"minecraft:stone\"}"))
                .get(0).getAsJsonObject().get("item").getAsString());
        assertEquals(0, RecipeCommands.results(parse("{\"type\":\"x\"}")).size());
    }

    @Test
    void gregTechOutputsKeepTheirChancesOutOfTenThousand() {
        JsonArray results = RecipeCommands.results(parse("{\"type\":\"gtceu:forge_hammer\",\"outputs\":{\"gtceu:item\":["
                + "{\"content\":{\"ingredient\":{\"item\":\"gtceu:tin_dust\"},\"count\":2},\"chance\":700},"
                + "{\"content\":{\"ingredient\":{\"item\":\"gtceu:ash_dust\"},\"count\":1},\"chance\":1111,\"maxChance\":9999},"
                + "{\"content\":{\"ingredient\":{\"item\":\"minecraft:charcoal\"},\"count\":1}}],"
                + "\"gtceu:fluid\":[{\"content\":{\"ingredient\":{\"fluid\":\"gtceu:creosote\"},\"amount\":250}}]}}"));
        assertEquals(3, results.size());
        assertEquals("gtceu:tin_dust", results.get(0).getAsJsonObject().get("item").getAsString());
        assertEquals(2, results.get(0).getAsJsonObject().get("count").getAsInt());
        assertEquals(0.07, results.get(0).getAsJsonObject().get("chance").getAsDouble(), 1e-9);
        assertEquals(1111.0 / 9999, results.get(1).getAsJsonObject().get("chance").getAsDouble(), 1e-9);
        assertFalse(results.get(2).getAsJsonObject().has("chance"));
    }

    @Test
    void renderIsOneRecipeALine() {
        assertEquals("[\n{\"id\":\"a:x\"},\n{\"id\":\"b:y\"}\n]\n",
                RecipeCommands.render(List.of(parse("{\"id\":\"a:x\"}"), parse("{\"id\":\"b:y\"}"))));
        assertEquals("[]\n", RecipeCommands.render(List.of()));
    }

    @Test
    void aSlotsAlternativesDoNotDependOnTheOrderTheTagListsThem() {
        List<String> oneOrder = RecipeCommands.distinctSorted(List.of("gtceu:wood_plate", "minecraft:oak_planks", "gtceu:wood_plate"));
        List<String> other = RecipeCommands.distinctSorted(List.of("minecraft:oak_planks", "gtceu:wood_plate"));
        assertEquals(List.of("gtceu:wood_plate", "minecraft:oak_planks"), oneOrder);
        assertEquals(oneOrder, other);
    }
}
