package dev.nc1107.packpack;

/** Domes to test the city plan on: the benchmark seed's first dome and made-up ones placed the way Lost Cities places them. */
final class DomeCitySites {

    /** The benchmark seed's first dome, as the server worked it out (centre, radius, airlock door). */
    static final DomeCity.Site BENCHMARK = new DomeCity.Site(637, -43, 127, 63.5, 576, -42, 114, 648, 136, "Kelp Landing");

    private DomeCitySites() {
    }

    /**
     * A dome on the first dome's grid cell with its door where the patched Lost Cities puts it (CitySphere.airlockDoorOf):
     * on the side facing the origin, in the glass one block over the street, 22 blocks to the side of the tube line.
     */
    static DomeCity.Site dome(int cx, int cy, int cz, float radius) {
        int gridX = Math.floorDiv(cx, 256) * 256 + 136;
        int gridZ = Math.floorDiv(cz, 256) * 256 + 136;
        int offset = gridZ - DomeCity.AIRLOCK_TUBE_CLEARANCE - cz;
        int glass = (int) radius;
        int along = (int) Math.floor(Math.sqrt(glass * glass - 1 - offset * offset));
        return new DomeCity.Site(cx, cy, cz, radius, cx - along, cy + 1, cz + offset, gridX, gridZ, "Test Haven");
    }
}
