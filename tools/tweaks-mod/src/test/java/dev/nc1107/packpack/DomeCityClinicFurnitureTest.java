package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

import dev.nc1107.packpack.DomeCityBuildings.Building;
import java.util.ArrayList;
import java.util.List;
import java.util.Set;
import java.util.stream.Stream;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.MethodSource;

/** The infirmary is furnished as a clinic: beds, seating, cabinets and lamplight, all of it standing on something. */
class DomeCityClinicFurnitureTest {

    private static final Set<String> HANGING = Set.of("mcwlights:chain_lantern", "mcwlights:bell_lantern", "mcwlights:copper_small_chandelier");

    static Stream<String> domes() {
        return DomeCityPreview.sites().keySet().stream().sorted();
    }

    private record Piece(int x, int y, int z, String state) {
        String id() {
            return state.split("\\[")[0];
        }

        String property(String name) {
            int at = state.indexOf(name + "=");
            if (at < 0) {
                return null;
            }
            int end = at + name.length() + 1;
            int stop = end;
            while (stop < state.length() && state.charAt(stop) != ',' && state.charAt(stop) != ']') {
                stop++;
            }
            return state.substring(end, stop);
        }
    }

    private static boolean solid(String state) {
        return state != null && !state.equals("minecraft:air") && !state.startsWith("minecraft:light[");
    }

    private static List<Piece> clinicPieces(DomeCity.Plan plan, DomeCity.Canvas canvas, Building b) {
        List<Piece> pieces = new ArrayList<>();
        for (int storey = 0; storey < b.floors; storey++) {
            int floor = plan.street + storey * DomeCity.STOREY;
            for (int p = b.rect.p0() + 1; p < b.rect.p1(); p++) {
                for (int q = b.rect.q0() + 1; q < b.rect.q1(); q++) {
                    for (int y = floor + 1; y < floor + DomeCity.STOREY; y++) {
                        int x = plan.frame.x(p, q);
                        int z = plan.frame.z(p, q);
                        String state = canvas.get(x, y, z);
                        if (solid(state)) {
                            pieces.add(new Piece(x, y, z, state));
                        }
                    }
                }
            }
        }
        return pieces;
    }

    private static int[] step(String facing) {
        return switch (facing) {
            case "north" -> new int[]{0, -1};
            case "south" -> new int[]{0, 1};
            case "east" -> new int[]{1, 0};
            default -> new int[]{-1, 0};
        };
    }

    @ParameterizedTest
    @MethodSource("domes")
    void theClinicHasBedsSeatsCabinetsAndLight(String dome) {
        DomeCity.Plan plan = DomeCity.plan(DomeCityPreview.sites().get(dome));
        DomeCity.Canvas canvas = DomeCity.wholeDome(plan.site);
        plan.draw(canvas);
        Building clinic = plan.buildings.stream().filter(x -> "clinic".equals(x.role)).findFirst().orElseThrow();
        List<Piece> pieces = clinicPieces(plan, canvas, clinic);

        long beds = pieces.stream().filter(x -> x.id().equals("minecraft:white_bed") && "head".equals(x.property("part"))).count();
        long seats = pieces.stream().filter(x -> x.id().startsWith("interiors:") && x.id().endsWith("_chair") || x.id().endsWith("_bench")).count();
        long storage = pieces.stream().filter(x -> x.id().endsWith("_cupboard") || x.id().endsWith("_drawer") || x.id().contains("shelf")).count();
        long lights = pieces.stream().filter(x -> HANGING.contains(x.id()) || x.id().contains("wall_lantern") || x.id().contains("sconce")
                || x.id().endsWith("steampunk_lamp") || x.id().equals("minecraft:candle")).count();
        assertTrue(beds >= 3, dome + ": " + beds + " beds");
        assertTrue(seats >= 2, dome + ": " + seats + " seats");
        assertTrue(storage >= 3, dome + ": " + storage + " cabinets and shelves");
        assertTrue(lights >= 3, dome + ": " + lights + " light sources");
        assertTrue(pieces.stream().anyMatch(x -> x.id().endsWith("sink")), dome + ": no washbasin");
    }

    @ParameterizedTest
    @MethodSource("domes")
    void nothingInTheClinicFloats(String dome) {
        DomeCity.Plan plan = DomeCity.plan(DomeCityPreview.sites().get(dome));
        DomeCity.Canvas canvas = DomeCity.wholeDome(plan.site);
        plan.draw(canvas);
        Building clinic = plan.buildings.stream().filter(x -> "clinic".equals(x.role)).findFirst().orElseThrow();
        for (Piece piece : clinicPieces(plan, canvas, clinic)) {
            String id = piece.id();
            if (id.equals("minecraft:cobweb") || id.equals("minecraft:ladder") || id.contains("_wall_sign")) {
                continue;
            }
            boolean supported;
            if (HANGING.contains(id) || id.equals("minecraft:lantern")) {
                supported = solid(canvas.get(piece.x(), piece.y() + 1, piece.z()));
            } else if (id.contains("wall") || id.contains("sconce") || id.endsWith("clock_block") || id.endsWith("notice_board")
                    || id.endsWith("blackboard") || id.endsWith("item_shelf") || id.endsWith("small_shelf")) {
                int[] wall = step(piece.property("facing").equals("north") ? "south" : piece.property("facing").equals("south") ? "north"
                        : piece.property("facing").equals("east") ? "west" : "east");
                supported = solid(canvas.get(piece.x() + wall[0], piece.y(), piece.z() + wall[1]));
            } else {
                supported = solid(canvas.get(piece.x(), piece.y() - 1, piece.z()));
            }
            assertTrue(supported, dome + ": " + piece.state() + " floats at " + piece.x() + " " + piece.y() + " " + piece.z());
        }
        assertEquals(1, plan.buildings.stream().filter(x -> "clinic".equals(x.role)).count());
    }
}
