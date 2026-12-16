package dev.nc1107.packpack;

/** The rectangle of blocks {@link StartPregen} generates, as Chunky takes it: a centre and half the sides. */
record PregenArea(double centreX, double centreZ, double radiusX, double radiusZ) {
    /** What a player at the edge still sees at the server's view distance of 10 chunks, and a chunk to spare. */
    static final int MARGIN = 11 * 16;

    /** Round the start and the whole of a dome, with everything seen on a straight course between them. */
    static PregenArea between(double startX, double startZ, double domeX, double domeZ, double domeRadius) {
        double minX = Math.min(startX, domeX - domeRadius) - MARGIN;
        double maxX = Math.max(startX, domeX + domeRadius) + MARGIN;
        double minZ = Math.min(startZ, domeZ - domeRadius) - MARGIN;
        double maxZ = Math.max(startZ, domeZ + domeRadius) + MARGIN;
        return new PregenArea((minX + maxX) / 2, (minZ + maxZ) / 2, (maxX - minX) / 2, (maxZ - minZ) / 2);
    }

    boolean contains(double x, double z) {
        return Math.abs(x - centreX) <= radiusX && Math.abs(z - centreZ) <= radiusZ;
    }
}
