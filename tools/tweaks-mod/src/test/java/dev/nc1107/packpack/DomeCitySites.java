package dev.nc1107.packpack;

/** Domes to test the city plan on: the benchmark seed's first dome and made-up ones placed the way Lost Cities places them. */
final class DomeCitySites {

    /** The benchmark seed's first dome, as the server worked it out (centre, radius, where the airlock's pier leaves the glass). */
    static final DomeCity.Site BENCHMARK = new DomeCity.Site(637, -43, 127, 63.5, 576, -42, 114, 648, 136, "Kelp Landing");

    private DomeCitySites() {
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
