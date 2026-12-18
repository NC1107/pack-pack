package dev.nc1107.packpack;

import java.util.Map;
import java.util.SplittableRandom;
import java.util.TreeMap;

/** Domes to test the city plan on: the benchmark seed's first dome and made-up ones placed the way Lost Cities places them. */
final class DomeCitySites {

    /** The benchmark seed's first dome, as the server worked it out (centre, radius, where the airlock's pier leaves the glass). */
    static final DomeCity.Site BENCHMARK = new DomeCity.Site(637, -43, 127, 63.5, 576, -42, 114, 648, 136, "Kelp Landing");

    /** How far Lost Cities moves a dome's centre from its chunk's middle, and the radii the pack's domes are rolled in. */
    private static final int CENTRE_JITTER = 8;
    private static final float SMALLEST = 62f;
    private static final float LARGEST = 74.4f;

    private DomeCitySites() {
    }

    /** The preview's domes and a spread of others the first dome could be, the same every run. */
    static Map<String, DomeCity.Site> many() {
        Map<String, DomeCity.Site> sites = new TreeMap<>(DomeCityPreview.sites());
        SplittableRandom random = new SplittableRandom(1107);
        for (int i = 0; i < 24; i++) {
            int cx = 640 + random.nextInt(-CENTRE_JITTER, CENTRE_JITTER + 1);
            int cz = 136 + random.nextInt(-CENTRE_JITTER, CENTRE_JITTER + 1);
            float radius = SMALLEST + (float) random.nextDouble() * (LARGEST - SMALLEST);
            sites.put("spread_" + i, dome(cx, -43, cz, radius));
        }
        return sites;
    }

    /**
     * A dome on the first dome's grid cell with its airlock's pier leaving the glass where the patched Lost Cities puts it
     * (CitySphere.airlockMouthOf): on the side facing the origin, one block over the street, AIRLOCK_LATERAL blocks to
     * the side of the middle of the centre chunk's row.
     */
    static DomeCity.Site dome(int cx, int cy, int cz, float radius) {
        int gridX = Math.floorDiv(cx, 256) * 256 + 136;
        int gridZ = Math.floorDiv(cz, 256) * 256 + 136;
        int offset = gridZ - WorldLayers.AIRLOCK_LATERAL - cz;
        int glass = (int) radius;
        int along = (int) Math.floor(Math.sqrt(glass * glass - 1 - offset * offset));
        return new DomeCity.Site(cx, cy, cz, radius, cx - along, cy + 1, cz + offset, gridX, gridZ, "Test Haven");
    }
}
