package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

import dev.nc1107.packpack.DomeCityBuildings.Building;
import dev.nc1107.packpack.DomeCityBuildings.Kind;
import java.util.HashSet;
import java.util.List;
import java.util.Set;
import java.util.stream.Stream;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.MethodSource;

class DomeCityGreenhouseFurnitureTest {

    static Stream<String> domes() {
        return DomeCityPreview.sites().keySet().stream().sorted();
    }

    private static boolean air(String state) {
        return state == null || state.equals("minecraft:air") || state.startsWith("minecraft:light[");
    }

    private static boolean lightSource(String state) {
        return state != null && (state.contains("lantern") || state.contains("lamp") || state.contains("candle") || state.contains("chandelier"));
    }

    @ParameterizedTest
    @MethodSource("domes")
    void theGreenhousesAreDressedWithLampsAndStandOnSomething(String dome) {
        DomeCity.Plan plan = DomeCity.plan(DomeCityPreview.sites().get(dome));
        DomeCity.Canvas canvas = DomeCity.wholeDome(plan.site);
        plan.draw(canvas);
        int greenhouses = 0;
        for (Building b : plan.buildings) {
            if (b.kind != Kind.GREENHOUSE) {
                continue;
            }
            greenhouses++;
            int pieces = 0;
            int lights = 0;
            int farmland = 0;
            int crops = 0;
            Set<String> kinds = new HashSet<>();
            for (int p = b.rect.p0() + 1; p < b.rect.p1(); p++) {
                for (int q = b.rect.q0() + 1; q < b.rect.q1(); q++) {
                    int x = plan.frame.x(p, q);
                    int z = plan.frame.z(p, q);
                    if (canvas.get(x, plan.street, z) != null && canvas.get(x, plan.street, z).startsWith("minecraft:farmland")) {
                        farmland++;
                    }
                    for (int y = plan.street + 1; y < plan.street + 5; y++) {
                        String state = canvas.get(x, y, z);
                        if (air(state)) {
                            continue;
                        }
                        String id = state.split("\\[")[0];
                        if (id.matches("minecraft:(wheat|carrots|potatoes|beetroots)") || id.equals("farmersdelight:cabbages")) {
                            crops++;
                        }
                        if (!id.startsWith("minecraft:") || id.contains("lantern") || id.contains("candle")) {
                            pieces++;
                            kinds.add(id);
                        }
                        if (lightSource(id)) {
                            lights++;
                        }
                        if (!id.startsWith("minecraft:") || id.equals("minecraft:chain") || id.contains("lantern") || id.contains("potted")) {
                            boolean held = !air(canvas.get(x, y - 1, z)) || !air(canvas.get(x, y + 1, z))
                                    || !air(canvas.get(x + 1, y, z)) || !air(canvas.get(x - 1, y, z))
                                    || !air(canvas.get(x, y, z + 1)) || !air(canvas.get(x, y, z - 1));
                            assertTrue(held, dome + ": " + id + " floats at " + x + "," + y + "," + z);
                        }
                    }
                }
            }
            String where = dome + " greenhouse " + b.rect + " (" + pieces + " pieces of " + kinds + ")";
            assertTrue(pieces >= 10 && kinds.size() >= 5, where);
            assertTrue(lights >= 3, where + " has " + lights + " lights");
            assertTrue(farmland >= 4 && crops >= 2, where + " has " + farmland + " farmland and " + crops + " crops");
        }
        assertTrue(greenhouses > 0, dome + " has no greenhouse");
        assertEquals(greenhouses, plan.buildings.stream().filter(b -> b.kind == Kind.GREENHOUSE).count());
    }

    @ParameterizedTest
    @MethodSource("domes")
    void everyBlockOfTheGreenhouseFurnitureIsAKnownId(String dome) {
        DomeCity.Plan plan = DomeCity.plan(DomeCityPreview.sites().get(dome));
        DomeCity.Canvas canvas = DomeCity.wholeDome(plan.site);
        plan.draw(canvas);
        List<String> mods = List.of("minecraft", "cluttered", "dustydecorations", "mcwlights", "handcrafted", "supplementaries", "farmersdelight");
        for (Building b : plan.buildings) {
            if (b.kind != Kind.GREENHOUSE) {
                continue;
            }
            for (int p = b.rect.p0(); p <= b.rect.p1(); p++) {
                for (int q = b.rect.q0(); q <= b.rect.q1(); q++) {
                    for (int y = plan.street; y <= plan.street + 5; y++) {
                        String state = canvas.get(plan.frame.x(p, q), y, plan.frame.z(p, q));
                        if (state != null) {
                            assertTrue(mods.contains(state.split(":")[0]), dome + ": " + state);
                        }
                    }
                }
            }
        }
    }
}
