package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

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
    void gregTechFluidsDurationPowerAndConditionsAreKept() {
        JsonObject json = new JsonObject();
        RecipeCommands.addMachineDetails(json, parse("{\"duration\":500,\"inputs\":{\"gtceu:fluid\":["
                + "{\"content\":{\"ingredient\":{\"fluid\":\"gtceu:chlorine\"},\"amount\":4000}},"
                + "{\"content\":{\"ingredient\":{\"fluid\":\"gtceu:lubricant\"},\"amount\":10},\"chance\":0}]},"
                + "\"outputs\":{\"gtceu:fluid\":[{\"content\":{\"ingredient\":{\"fluid\":\"gtceu:water\"},\"amount\":900},"
                + "\"chance\":5000}]},\"tickInputs\":{\"gtceu:eu\":[{\"content\":120}]},"
                + "\"recipeConditions\":[{\"type\":\"gtceu:dimension\",\"dimension\":\"minecraft:overworld\"}],\"data\":{\"ebf_temp\":1800}}"));
        JsonArray in = json.getAsJsonArray("fluids");
        assertEquals(2, in.size());
        assertEquals("gtceu:chlorine", in.get(0).getAsJsonObject().getAsJsonArray("fluids").get(0).getAsString());
        assertEquals(4000, in.get(0).getAsJsonObject().get("amount").getAsInt());
        assertTrue(in.get(1).getAsJsonObject().get("kept").getAsBoolean());
        assertEquals(0.5, json.getAsJsonArray("fluidResults").get(0).getAsJsonObject().get("chance").getAsDouble());
        assertEquals(500, json.get("duration").getAsInt());
        assertEquals(120, json.get("eut").getAsInt());
        assertEquals(1800, json.getAsJsonObject("data").get("ebf_temp").getAsInt());
        assertEquals(1, json.getAsJsonArray("conditions").size());
    }

    @Test
    void aRecipeOfAnotherModGetsNoMachineDetails() {
        JsonObject json = new JsonObject();
        RecipeCommands.addMachineDetails(json, parse("{\"type\":\"minecraft:crafting_shaped\",\"result\":{\"id\":\"minecraft:stone\"}}"));
        assertEquals(0, json.size());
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
