package dev.nc1107.packpack;

/**
 * Where on the hull a plot cell is, in the words a crew would use: the bow is the plot's +x end ({@link ShipSense#LOCAL_FORWARD}),
 * so port is -z and starboard +z. The hull is cut in thirds along its length; a cell on the centreline is named by its
 * height instead, keel or top, and by its end alone when it is in the middle third of the height too.
 *
 * @param end      bow, midship or stern
 * @param side     port, starboard, keel, top, or null for the middle of the centreline
 */
record HullSide(String end, String side) {
    static HullSide of(int x, int y, int z, int minX, int minY, int minZ, int maxX, int maxY, int maxZ) {
        return new HullSide(end(x, minX, maxX), side(y, z, minY, minZ, maxY, maxZ));
    }

    private static String end(int x, int minX, int maxX) {
        double along = third(x, minX, maxX);
        return along >= 2 ? "bow" : along < 1 ? "stern" : "midship";
    }

    private static String side(int y, int z, int minY, int minZ, int maxY, int maxZ) {
        double centre = (minZ + maxZ) / 2.0;
        if (z < centre - 0.25) {
            return "port";
        }
        if (z > centre + 0.25) {
            return "starboard";
        }
        double height = third(y, minY, maxY);
        return height < 1 ? "keel" : height >= 2 ? "top" : null;
    }

    /** Which third of [min, max] a cell is in, as 0 to 3, by the middle of the cell. */
    private static double third(int at, int min, int max) {
        return 3.0 * (at - min + 0.5) / (max - min + 1);
    }

    /** As the log and the tests read it: "port bow", "bow keel", "bow". */
    String words() {
        if (side == null) {
            return end;
        }
        return side.equals("port") || side.equals("starboard") ? side + " " + end : end + " " + side;
    }
}
