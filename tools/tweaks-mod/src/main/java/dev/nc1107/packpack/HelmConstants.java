package dev.nc1107.packpack;

import com.google.gson.JsonObject;
import com.google.gson.JsonParser;

import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.UncheckedIOException;
import java.nio.charset.StandardCharsets;

/**
 * The tuning numbers the helm and the telemetry share with the e2e route simulator, read from
 * packpack/helm_constants.json on the classpath. The same file is read by tools/e2e, so a number
 * changed there changes the ship and the simulation together.
 */
public final class HelmConstants {
    private static final String RESOURCE = "/packpack/helm_constants.json";
    private static final JsonObject ROOT = load();

    private HelmConstants() {
    }

    private static JsonObject load() {
        try (InputStream in = HelmConstants.class.getResourceAsStream(RESOURCE)) {
            if (in == null) {
                throw new IllegalStateException("missing " + RESOURCE);
            }
            return JsonParser.parseReader(new InputStreamReader(in, StandardCharsets.UTF_8)).getAsJsonObject();
        } catch (IOException e) {
            throw new UncheckedIOException(e);
        }
    }

    public static double number(String section, String key) {
        return ROOT.getAsJsonObject(section).get(key).getAsDouble();
    }

    public static int integer(String section, String key) {
        return ROOT.getAsJsonObject(section).get(key).getAsInt();
    }

    /** A number the file does not have to carry: the default is what the e2e simulator assumes for it. */
    public static double number(String section, String key, double fallback) {
        JsonObject object = ROOT.has(section) ? ROOT.getAsJsonObject(section) : null;
        return object != null && object.has(key) ? object.get(key).getAsDouble() : fallback;
    }

    /** The two items that make up a link frequency, by name (AHEAD, BRAKE and the rest). */
    public static String[] frequency(String name) {
        var items = ROOT.getAsJsonObject("frequencies").getAsJsonArray(name);
        return new String[]{items.get(0).getAsString(), items.get(1).getAsString()};
    }
}
