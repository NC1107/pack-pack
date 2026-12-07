package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import java.io.File;
import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.net.URISyntaxException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Arrays;
import java.util.HashSet;
import java.util.List;
import java.util.Set;
import java.util.regex.Pattern;
import java.util.stream.Collectors;
import org.junit.jupiter.api.Test;

/** Every item has a model, so the models name the items; the tab has to hold each of them and each needs a name. */
class PackPackTabTest {

    private static Set<String> itemsWithAModel() throws URISyntaxException {
        var directory = PackPackTabTest.class.getResource("/assets/packpack_tweaks/models/item");
        assertTrue(directory != null, "no item models");
        File[] models = new File(directory.toURI()).listFiles((dir, name) -> name.endsWith(".json"));
        assertTrue(models != null && models.length > 0);
        return Arrays.stream(models).map(file -> file.getName().replace(".json", "")).collect(Collectors.toSet());
    }

    private static JsonObject lang() throws IOException {
        try (InputStream in = PackPackTabTest.class.getResourceAsStream("/assets/packpack_tweaks/lang/en_us.json")) {
            assertTrue(in != null);
            return JsonParser.parseReader(new InputStreamReader(in, StandardCharsets.UTF_8)).getAsJsonObject();
        }
    }

    @Test
    void theTabHoldsEveryItemTheModHasAModelFor() throws URISyntaxException {
        assertEquals(itemsWithAModel(), new HashSet<>(TabOrder.ITEMS));
    }

    @Test
    void everyBlockAndItemTheSourceRegistersIsInTheTab() throws IOException {
        Pattern registration = Pattern.compile("(?:BLOCKS|ITEMS)\\.register(?:SimpleItem)?\\(\\s*\"(\\w+)\"");
        Set<String> registered = new HashSet<>();
        try (var sources = Files.walk(Path.of("src/main/java"))) {
            for (Path source : sources.filter(path -> path.toString().endsWith(".java")).toList()) {
                var matcher = registration.matcher(Files.readString(source));
                while (matcher.find()) {
                    registered.add(matcher.group(1));
                }
            }
        }
        assertTrue(registered.size() >= 13, "found only " + registered);
        registered.removeAll(TabOrder.ITEMS);
        assertTrue(registered.isEmpty(), "registered but not in the tab: " + registered);
    }

    @Test
    void theTabListsNoItemTwice() {
        assertEquals(TabOrder.ITEMS.size(), new HashSet<>(TabOrder.ITEMS).size());
    }

    @Test
    void theTabAndEveryItemHaveAName() throws IOException {
        JsonObject lang = lang();
        assertEquals("Pack Pack", lang.get("itemGroup.packpack_tweaks").getAsString());
        List<String> missing = TabOrder.ITEMS.stream()
                .filter(id -> !lang.has("item.packpack_tweaks." + id) && !lang.has("block.packpack_tweaks." + id))
                .toList();
        assertTrue(missing.isEmpty(), "no name for " + missing);
    }
}
