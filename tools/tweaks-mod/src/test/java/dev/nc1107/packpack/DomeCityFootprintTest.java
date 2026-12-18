package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertTrue;

import dev.nc1107.packpack.DomeCityBuildings.Building;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.TreeMap;
import java.util.function.Consumer;
import java.util.stream.Stream;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.MethodSource;

/**
 * Buildings are checked by the blocks they actually draw, not the lots the planner gave them: an awning, a sign, a
 * greenhouse frame or a lamp post that reaches past a lot can still run into the next building.
 */
class DomeCityFootprintTest {

    private static final Map<String, DomeCity.Site> SITES = DomeCitySites.many();

    static Stream<String> domes() {
        return SITES.keySet().stream();
    }

    /**
     * What stands in the city, each drawn on its own: the buildings with their frontage, the hall, the council tower,
     * the spire, the bridges, the terraces with their stairs, the parks, the kelp tanks, the groves, the plaza and the lamps.
     */
    private static Map<String, Consumer<DomeCity.Painter>> things(DomeCity.Plan plan) {
        Map<String, Consumer<DomeCity.Painter>> things = new LinkedHashMap<>();
        for (Building b : plan.buildings) {
            things.put(b.kind + " " + b.rect + " " + b.front, g -> {
                b.draw(g);
                DomeCityStreet.frontage(plan, g, b);
            });
        }
        int n = 0;
        for (DomeCity.Piece piece : plan.pieces) {
            if (piece instanceof DomeCityCivic.Hall || piece instanceof DomeCityCivic.Spire || piece instanceof DomeCityTower
                    || piece instanceof DomeCityTerraces.Piece || piece instanceof DomeCityParks.Grove) {
                things.put(piece.getClass().getSimpleName(), piece::draw);
            } else if (piece instanceof DomeCityBridges.Bridge || piece instanceof DomeCityParks.Park || piece instanceof DomeCityParks.KelpTank) {
                things.put(piece.getClass().getSimpleName() + " " + piece.bounds() + " #" + n++, piece::draw);
            }
        }
        things.put("plaza", g -> DomeCityProps.plaza(plan, g));
        things.put("forecourt", g -> DomeCityProps.forecourt(plan, g));
        for (int[] lamp : DomeCityProps.lampSites(plan)) {
            things.put("lamp " + lamp[0] + "," + lamp[1], g -> DomeCityStreet.lampPost(plan, g, lamp[0], lamp[1]));
        }
        return things;
    }

    @ParameterizedTest
    @MethodSource("domes")
    void noTwoThingsDrawIntoTheSameBlock(String dome) {
        DomeCity.Site site = SITES.get(dome);
        DomeCity.Plan plan = DomeCity.plan(site);
        DomeCity.Canvas canvas = DomeCity.wholeDome(site);
        // Drawing the plan once ties the canvas to it, so the painter clips to the glass as the game's does. Each thing
        // is then drawn alone over the bare ground, which the rooms look at to find free spots.
        plan.draw(canvas);
        DomeCity.Painter painter = new DomeCity.Painter(canvas, plan.frame, plan.street);
        Arrays.fill(canvas.states, null);
        DomeCityGround.draw(plan, painter);
        String[] ground = canvas.states.clone();
        int[] owner = new int[canvas.states.length];
        Arrays.fill(owner, -1);
        List<String> names = new ArrayList<>();
        Map<String, Integer> clashes = new TreeMap<>();
        Map<String, String> example = new TreeMap<>();
        // The ground is everyone's floor, so a clash is only above it.
        int layer = canvas.sizeX * canvas.sizeZ;
        int aboveStreet = (plan.street + 1 - canvas.y0) * layer;
        for (Map.Entry<String, Consumer<DomeCity.Painter>> thing : things(plan).entrySet()) {
            int id = names.size();
            names.add(thing.getKey());
            System.arraycopy(ground, 0, canvas.states, 0, ground.length);
            thing.getValue().accept(painter);
            for (int i = aboveStreet; i < canvas.states.length; i++) {
                if (Objects.equals(canvas.states[i], ground[i])) {
                    continue;
                }
                if (owner[i] >= 0) {
                    String pair = names.get(owner[i]) + " | " + thing.getKey();
                    clashes.merge(pair, 1, Integer::sum);
                    int x = i % canvas.sizeX + canvas.x0;
                    int z = (i / canvas.sizeX) % canvas.sizeZ + canvas.z0;
                    int y = i / layer + canvas.y0;
                    example.putIfAbsent(pair, x + " " + y + " " + z + " " + canvas.states[i]);
                } else {
                    owner[i] = id;
                }
            }
        }
        StringBuilder report = new StringBuilder();
        clashes.forEach((pair, n) -> report.append("\n  ").append(pair).append(": ").append(n).append(" blocks, e.g. ").append(example.get(pair)));
        assertTrue(clashes.isEmpty(), dome + ": " + clashes.size() + " pairs draw into each other" + report);
    }
}
