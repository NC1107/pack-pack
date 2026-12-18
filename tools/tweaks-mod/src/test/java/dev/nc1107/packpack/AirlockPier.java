package dev.nc1107.packpack;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import java.io.IOException;
import java.io.UncheckedIOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;

/**
 * The airlock's pier as the patched Lost Cities builds it, laid on a city canvas so the tests walk in the way a player
 * does: through the door onto the landing, down the steps and through the vestibule into the dome. The blueprint is
 * the one {@code tools/airlock_pier.py} keeps and check_worldgen holds the generated world to, read from
 * {@code tests/e2e/fixtures/airlock_pier.json} rather than copied, so the two cannot drift.
 */
final class AirlockPier {

    /** A cell of the pier: {@code along} from the mouth in the glass out to the door, {@code across} to the clockwise side, {@code up} from the street. */
    record Cell(int along, int across, int up, String kind) {
    }

    record Blueprint(int rise, int pier, List<Cell> cells) {
    }

    private static final String[] COMPASS = {"north", "east", "south", "west"};
    private static final Map<String, String> BLOCKS = Map.of(
            "frame", "packpack_tweaks:dome_glass",
            "support", "packpack_tweaks:dome_hull",
            "door", "packpack_tweaks:dome_airlock",
            "light", "minecraft:sea_lantern",
            "inside", "minecraft:air",
            "ladder", "minecraft:ladder");

    private static Blueprint blueprint;

    private AirlockPier() {
    }

    static synchronized Blueprint blueprint() {
        if (blueprint == null) {
            String dir = System.getProperty("packpack.e2eFixtures");
            if (dir == null) {
                throw new IllegalStateException("build.gradle sets packpack.e2eFixtures to tests/e2e/fixtures");
            }
            try {
                JsonObject json = JsonParser.parseString(Files.readString(Path.of(dir, "airlock_pier.json"))).getAsJsonObject();
                List<Cell> cells = new ArrayList<>();
                for (JsonElement e : json.getAsJsonArray("cells")) {
                    JsonArray a = e.getAsJsonArray();
                    cells.add(new Cell(a.get(0).getAsInt(), a.get(1).getAsInt(), a.get(2).getAsInt(), a.get(3).getAsString()));
                }
                blueprint = new Blueprint(json.get("rise").getAsInt(), json.get("pier").getAsInt(), List.copyOf(cells));
            } catch (IOException e) {
                throw new UncheckedIOException(e);
            }
        }
        return blueprint;
    }

    /** A canvas holding the whole dome and its pier out past the door and the ladder. */
    static DomeCity.Canvas canvas(DomeCity.Site site) {
        int r = (int) Math.ceil(site.radius()) + blueprint().pier() + 3;
        return new DomeCity.Canvas(site.cx() - r, site.cy() - DomeCity.GROUND_DEPTH, site.cz() - r, 2 * r + 1,
                DomeCity.GROUND_DEPTH + (int) Math.ceil(site.radius()) + 2, 2 * r + 1);
    }

    /** The world cell of a blueprint cell of the plan's dome: the site's door is the pier's mouth, one block over the street. */
    static int[] at(DomeCity.Plan plan, int along, int across, int up) {
        DomeCity.Site s = plan.site;
        int ox = plan.frame.x(1, 0) - plan.frame.x(0, 0);
        int oz = plan.frame.z(1, 0) - plan.frame.z(0, 0);
        return new int[]{s.doorX() + ox * along - oz * across, s.doorY() - 1 + up, s.doorZ() + oz * along + ox * across};
    }

    /** Lays the pier over what the plan drew, as Lost Cities builds it after the city: its blocks win. */
    static void lay(DomeCity.Plan plan, DomeCity.Canvas c) {
        for (Cell cell : blueprint().cells()) {
            int[] xyz = at(plan, cell.along(), cell.across(), cell.up());
            if (c.contains(xyz[0], xyz[1], xyz[2])) {
                c.states[index(c, xyz)] = state(plan, cell.kind());
            }
        }
    }

    /** What the plan drew in the pier's cells before it was laid: anything there is the city in the pier's way. */
    static List<String> overlaps(DomeCity.Plan plan, DomeCity.Canvas c) {
        List<String> found = new ArrayList<>();
        for (Cell cell : blueprint().cells()) {
            int[] xyz = at(plan, cell.along(), cell.across(), cell.up());
            if (c.contains(xyz[0], xyz[1], xyz[2]) && c.states[index(c, xyz)] != null) {
                found.add(cell + " holds " + c.states[index(c, xyz)]);
            }
        }
        return found;
    }

    /** Where a player stands who comes in through the door: on the landing, at the top of the steps (DomeAirlock.insideOf). */
    static int[] landing(DomeCity.Plan plan) {
        Blueprint b = blueprint();
        return at(plan, b.rise() + 1, 0, b.rise() + 1);
    }

    private static int index(DomeCity.Canvas c, int[] xyz) {
        return ((xyz[1] - c.y0) * c.sizeZ + (xyz[2] - c.z0)) * c.sizeX + (xyz[0] - c.x0);
    }

    private static String state(DomeCity.Plan plan, String kind) {
        if (!kind.equals("step")) {
            return BLOCKS.get(kind);
        }
        int ox = plan.frame.x(1, 0) - plan.frame.x(0, 0);
        int oz = plan.frame.z(1, 0) - plan.frame.z(0, 0);
        int facing = oz < 0 ? 0 : ox > 0 ? 1 : oz > 0 ? 2 : 3;
        return "minecraft:dark_prismarine_stairs[facing=" + COMPASS[facing] + ",half=bottom,shape=straight,waterlogged=false]";
    }
}
