package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.util.HashSet;
import java.util.Optional;
import java.util.Set;
import org.junit.jupiter.api.Test;

class VentLayoutTest {
    @Test
    void sitesAreTheOnesTheWorldgenToolsComputeToo() {
        assertEquals(Optional.of(new VentLayout.Site(1232, 630)), VentLayout.site(0, 0));
        assertEquals(Optional.of(new VentLayout.Site(1163, -445)), VentLayout.site(0, -1));
        assertEquals(Optional.of(new VentLayout.Site(2192, 637)), VentLayout.site(1, 0));
        assertEquals(Optional.of(new VentLayout.Site(3143, 3644)), VentLayout.site(2, 3));
        assertEquals(Optional.of(new VentLayout.Site(-1967, -1459)), VentLayout.site(-3, -2));
    }

    @Test
    void noFieldLiesNearTheStart() {
        assertEquals(Optional.empty(), VentLayout.site(-1, 0));
        assertEquals(Optional.empty(), VentLayout.site(-1, -1));
        for (long i = -6; i <= 6; i++) {
            for (long j = -6; j <= 6; j++) {
                VentLayout.site(i, j).ifPresent(s -> assertTrue(Math.hypot(s.x(), s.z()) > VentLayout.FREE_RADIUS - VentLayout.JITTER * 2));
            }
        }
    }

    @Test
    void theNearestFieldToTheStartIsAFewHundredBlocksFromTheFirstDome() {
        VentLayout.Site first = VentLayout.nearest(648, 136).orElseThrow();
        double fromFirstDome = Math.hypot(first.x() - 648, first.z() - 136);
        assertTrue(fromFirstDome > 500 && fromFirstDome < 900, "" + fromFirstDome);
    }

    @Test
    void nearestAndNearAgree() {
        VentLayout.Site site = VentLayout.nearest(1200, 600).orElseThrow();
        assertTrue(VentLayout.near(1200, 600, 100).contains(site));
        assertTrue(VentLayout.isSite(site.x(), site.z()));
        assertFalse(VentLayout.isSite(site.x() + 1, site.z()));
    }

    @Test
    void aFieldHasTheSameCentralChimneyClustersAndDiamondEveryTime() {
        VentLayout.Site site = VentLayout.site(0, 0).orElseThrow();
        VentLayout.Plan plan = VentLayout.plan(site);
        assertEquals(plan, VentLayout.plan(site));
        assertEquals(new VentLayout.Chimney(0, 0, VentLayout.CENTRAL_HEIGHT, 5, 0, 0, VentLayout.Top.CORE), plan.chimneys().get(0));
        assertTrue(plan.chimneys().size() >= 9);
        Set<VentLayout.Ore> kinds = new HashSet<>();
        long cassiterite = 0;
        for (VentLayout.OreSpot spot : plan.ores()) {
            kinds.add(spot.ore());
            cassiterite += spot.ore() == VentLayout.Ore.CASSITERITE ? 1 : 0;
            assertTrue(Math.hypot(spot.dx(), spot.dz()) <= VentLayout.FIELD_RADIUS);
        }
        assertEquals(Set.of(VentLayout.Ore.values()), kinds);
        assertTrue(cassiterite * 2 > plan.ores().size() * 0.35, "cassiterite is the common ore");
        long diamonds = plan.ores().stream().filter(s -> s.ore() == VentLayout.Ore.DIAMOND).count();
        assertTrue(diamonds >= 1 && diamonds <= 3, "diamonds " + diamonds);
        assertEquals(plan.ores().size(), new HashSet<>(plan.ores().stream().map(s -> s.dx() + "," + s.dz()).toList()).size());
    }

    @Test
    void everyFieldHasEnoughOreOfEveryKind() {
        for (long i = -4; i <= 4; i++) {
            for (long j = -4; j <= 4; j++) {
                VentLayout.Site site = VentLayout.site(i, j).orElse(null);
                if (site == null) {
                    continue;
                }
                var counts = new java.util.EnumMap<VentLayout.Ore, Integer>(VentLayout.Ore.class);
                VentLayout.plan(site).ores().forEach(spot -> counts.merge(spot.ore(), 1, Integer::sum));
                assertTrue(counts.getOrDefault(VentLayout.Ore.CASSITERITE, 0) >= 12, site + " " + counts);
                assertTrue(counts.getOrDefault(VentLayout.Ore.GALENA, 0) >= 4, site + " " + counts);
                assertTrue(counts.getOrDefault(VentLayout.Ore.SPHALERITE, 0) >= 2, site + " " + counts);
                assertTrue(counts.getOrDefault(VentLayout.Ore.PYRITE, 0) >= 2, site + " " + counts);
                assertTrue(counts.getOrDefault(VentLayout.Ore.DIAMOND, 0) >= 1, site + " " + counts);
                assertTrue(counts.values().stream().mapToInt(Integer::intValue).sum() >= 30, site + " " + counts);
            }
        }
    }

    @Test
    void everyOreStandsOnRockThatRisesOverTheFloorAndUnderNoChimneyTop() {
        VentLayout.Plan plan = VentLayout.plan(VentLayout.site(1, 1).orElseThrow());
        for (VentLayout.OreSpot spot : plan.ores()) {
            assertEquals(plan.rockHeight(spot.dx(), spot.dz()), spot.dy());
            assertTrue(spot.dy() >= 1 && spot.dy() <= 4, "" + spot);
        }
    }

    @Test
    void chimneysDifferInHeightAndLeanAndOnlyTheCentralOneCarriesTheCore() {
        VentLayout.Plan plan = VentLayout.plan(VentLayout.site(0, 0).orElseThrow());
        assertEquals(1, plan.chimneys().stream().filter(c -> c.top() == VentLayout.Top.CORE).count());
        assertTrue(plan.chimneys().stream().filter(c -> c.top() == VentLayout.Top.SMOKER).count() >= 3);
        assertTrue(plan.chimneys().stream().anyMatch(c -> c.top() == VentLayout.Top.BROKEN));
        assertTrue(plan.chimneys().stream().anyMatch(c -> c.tipDx() != 0 || c.tipDz() != 0));
        assertTrue(plan.chimneys().stream().mapToInt(VentLayout.Chimney::height).distinct().count() >= 5);
        assertEquals(VentLayout.CENTRAL_HEIGHT, plan.rockHeight(0, 0));
    }

    @Test
    void theScorchedFloorIsLargeAndIrregularAndHasSeams() {
        VentLayout.Scorch scorch = VentLayout.plan(VentLayout.site(0, 0).orElseThrow()).scorch();
        double least = Double.MAX_VALUE;
        double most = 0;
        for (int degrees = 0; degrees < 360; degrees += 5) {
            double reach = scorch.reach((int) Math.round(Math.cos(Math.toRadians(degrees)) * 100), (int) Math.round(Math.sin(Math.toRadians(degrees)) * 100));
            least = Math.min(least, reach);
            most = Math.max(most, reach);
        }
        assertTrue(least > 25 && most < VentLayout.FLAT_RADIUS, least + " " + most);
        assertTrue(most - least > 3, "the edge wanders");
        int seamBlocks = 0;
        for (int x = -36; x <= 36; x++) {
            for (int z = -36; z <= 36; z++) {
                seamBlocks += scorch.seam(x, z) ? 1 : 0;
            }
        }
        assertTrue(seamBlocks > 40, "" + seamBlocks);
    }

    @Test
    void theCoreStandsOnTheCentralChimneysTop() {
        assertEquals(VentLayout.FLOOR_Y - 1 + VentLayout.CENTRAL_HEIGHT, VentLayout.coreY());
    }
}
