package dev.nc1107.packpack;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

/**
 * Writes the first dome's city plan for a few domes as JSON, with the airlock's pier Lost Cities builds, for {@code tools/dome_view.py plan} to draw, so a layout
 * can be judged without booting the game: {@code ./gradlew domeCityPreview} (into {@code run/dome-city/plans} of the
 * checkout, or the folder given as {@code -Pout}).
 */
public final class DomeCityPreview {

    private DomeCityPreview() {
    }

    /** The benchmark seed's first dome, and the smallest and largest domes with the door as far to the side as it goes. */
    static Map<String, DomeCity.Site> sites() {
        Map<String, DomeCity.Site> sites = new HashMap<>();
        sites.put("benchmark", DomeCitySites.BENCHMARK);
        sites.put("small_far_door", DomeCitySites.dome(640, -43, 144, 61.2f));
        sites.put("large_near_door", DomeCitySites.dome(656, -43, 128, 74.6f));
        sites.put("large_far_door", DomeCitySites.dome(629, -43, 145, 73.1f));
        return sites;
    }

    public static void main(String[] args) throws IOException {
        Path out = Path.of(args.length > 0 ? args[0] : "run/dome-city/plans");
        Files.createDirectories(out);
        for (Map.Entry<String, DomeCity.Site> entry : sites().entrySet()) {
            DomeCity.Site site = entry.getValue();
            DomeCity.Plan plan = DomeCity.plan(site);
            DomeCity.Canvas canvas = AirlockPier.canvas(site);
            plan.draw(canvas);
            AirlockPier.lay(plan, canvas);
            Path file = out.resolve(entry.getKey() + ".json");
            Files.writeString(file, json(plan, canvas));
            System.out.println(file + " " + plan.buildings.size() + " buildings");
        }
    }

    static String json(DomeCity.Plan plan, DomeCity.Canvas canvas) {
        Map<String, Integer> index = new HashMap<>();
        List<String> palette = new ArrayList<>();
        palette.add("minecraft:air");
        index.put("minecraft:air", 0);
        StringBuilder blocks = new StringBuilder();
        for (int i = 0; i < canvas.states.length; i++) {
            String state = canvas.states[i] == null ? "minecraft:air" : canvas.states[i];
            Integer id = index.get(state);
            if (id == null) {
                id = palette.size();
                palette.add(state);
                index.put(state, id);
            }
            if (i > 0) {
                blocks.append(',');
            }
            blocks.append(id);
        }
        StringBuilder text = new StringBuilder("{");
        DomeCity.Site s = plan.site;
        text.append("\"centre\":[").append(s.cx()).append(',').append(s.cy()).append(',').append(s.cz()).append("],");
        text.append("\"radius\":").append(s.radius()).append(',');
        text.append("\"door\":[").append(s.doorX()).append(',').append(s.doorY()).append(',').append(s.doorZ()).append("],");
        text.append("\"name\":\"").append(s.name()).append("\",");
        text.append("\"origin\":[").append(canvas.x0).append(',').append(canvas.y0).append(',').append(canvas.z0).append("],");
        text.append("\"size\":[").append(canvas.sizeX).append(',').append(canvas.sizeY).append(',').append(canvas.sizeZ).append("],");
        text.append("\"landmarks\":{");
        boolean first = true;
        for (Map.Entry<String, int[]> landmark : plan.landmarks.entrySet()) {
            int[] v = landmark.getValue();
            text.append(first ? "" : ",").append('"').append(landmark.getKey()).append("\":[");
            if (v.length >= 2) {
                text.append(plan.frame.x(v[0], v[1])).append(',').append(plan.frame.z(v[0], v[1]));
                for (int i = 2; i < v.length; i++) {
                    text.append(',').append(v[i]);
                }
            } else {
                text.append(v[0]);
            }
            text.append(']');
            first = false;
        }
        text.append("},");
        text.append("\"extras\":").append(canvas.extras.size()).append(',');
        text.append("\"palette\":[");
        for (int i = 0; i < palette.size(); i++) {
            text.append(i > 0 ? "," : "").append('"').append(palette.get(i)).append('"');
        }
        text.append("],\"blocks\":[").append(blocks).append("]}");
        return text.toString();
    }
}
