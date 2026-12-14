package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertEquals;

import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import java.util.List;
import org.junit.jupiter.api.Test;

class RegistryCommandsTest {
    @Test
    void theFileHoldsEachListOneIdALineAndParsesAsJson() {
        String text = RegistryCommands.render(List.of("minecraft:apple", "minecraft:stone"), List.of("minecraft:cod"), List.of());
        assertEquals("{\n\"advancements\": [],\n\"entities\": [\n\"minecraft:cod\"\n],\n\"items\": [\n\"minecraft:apple\",\n\"minecraft:stone\"\n]\n}\n", text);
        JsonObject parsed = JsonParser.parseString(text).getAsJsonObject();
        assertEquals(2, parsed.getAsJsonArray("items").size());
        assertEquals(0, parsed.getAsJsonArray("advancements").size());
    }
}
