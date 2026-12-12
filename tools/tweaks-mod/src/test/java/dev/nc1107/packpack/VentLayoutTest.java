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
        assertEquals(new VentLayout.Chimney(0, 0, VentLayout.CENTRAL_HEIGHT, 3), plan.chimneys().get(0));
        assertTrue(plan.chimneys().size() >= 6);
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
    void noOreStandsUnderAChimney() {
        VentLayout.Plan plan = VentLayout.plan(VentLayout.site(1, 1).orElseThrow());
        for (VentLayout.OreSpot spot : plan.ores()) {
            for (VentLayout.Chimney c : plan.chimneys()) {
                assertTrue(Math.hypot(spot.dx() - c.dx(), spot.dz() - c.dz()) > c.radius() + 1);
            }
        }
    }

    @Test
    void theCoreStandsOnTheCentralChimneysTop() {
        assertEquals(VentLayout.FLOOR_Y - 1 + VentLayout.CENTRAL_HEIGHT, VentLayout.coreY());
    }
}
