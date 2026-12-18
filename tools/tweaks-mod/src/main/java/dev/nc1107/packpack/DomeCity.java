package dev.nc1107.packpack;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.SplittableRandom;

/**
 * The planned city inside the first dome: a main street from the airlock to the council hall in the middle, a plaza
 * round the hall, a ring road, and quarters that read as places (stores by the airlock, homes, gardens, the works),
 * with buildings tall in the middle and low at the edge so the glass cuts none of them.
 * <p>
 * The plan is a pure function of the dome (its centre, radius, airlock door and the tube grid point), so every chunk
 * of the dome works out the same city on its own, in any order and on any worldgen thread, and draws only its own
 * blocks ({@link #draw}). Lost Cities still makes the shell, the airlock and the tubes; {@link DomeCityFeature} lays
 * this plan over what it built inside the glass.
 * <p>
 * Layout is in a frame of the dome's own: {@code p} runs from the centre towards the airlock side, {@code q} to the
 * clockwise side of that, so one plan fits whichever side of the dome the airlock is on.
 */
final class DomeCity {

    /** How far the doors of the domes sit to the side of the tube line (CitySphere.AIRLOCK_TUBE_CLEARANCE). */
    static final int AIRLOCK_TUBE_CLEARANCE = 22;
    /** Blocks the airlock tube runs into the dome from its door, the door included. */
    static final int AIRLOCK_DEPTH = 5;
    /** How far under the street the plan rebuilds the ground: Lost Cities' cellars and sunken lots go this deep. */
    static final int GROUND_DEPTH = 16;
    /** Lowest a building's roof stays under the glass. */
    static final int GLASS_MARGIN = 4;
    static final int STOREY = 5;
    /**
     * The storey the city's upper walkways run on: its floor is level with the council hall's roof, so the bridges
     * off the roof, the gates over the avenues and the skyways between the towers are one walk above the streets.
     */
    static final int WALK_STOREY = 3;
    /** The spire's square: the spire and an arcade round it, and room to walk round that. */
    static final int SPIRE_SQUARE_HALF = 6;
    /** How far the plaza stretches past its square towards a far door's line before the spire gets a square of its own. */
    static final int MAX_PLAZA_STRETCH = 4;

    /** The dome the city is planned for. The street's top block is at {@code cy}, the airlock door's lower block one up. */
    record Site(int cx, int cy, int cz, double radius, int doorX, int doorY, int doorZ, int gridX, int gridZ, String name) {
    }

    /** What a block entity of the plan holds once it is placed: a chest's loot, a sign's lines or a lectern's book. */
    record Extra(String lootTable, List<String> sign, String title, List<String> pages) {
        static Extra loot(String table) {
            return new Extra(table, List.of(), null, List.of());
        }

        static Extra sign(String... lines) {
            return new Extra(null, List.of(lines), null, List.of());
        }

        static Extra book(String title, String... pages) {
            return new Extra(null, List.of(), title, List.of(pages));
        }
    }

    /** The loot table of the city's chests: the same one Lost Cities' dome chests roll. */
    static final String CITY_LOOT = "packpack:chests/dome_city";

    // ---- the dome's frame ---------------------------------------------------------------------------------

    /** The four ways in the dome's frame, clockwise: towards the airlock side, its clockwise side, inwards, back. */
    enum Dir {
        OUT(1, 0), SIDE(0, 1), IN(-1, 0), BACK(0, -1);

        final int dp;
        final int dq;

        Dir(int dp, int dq) {
            this.dp = dp;
            this.dq = dq;
        }

        Dir opposite() {
            return values()[(ordinal() + 2) % 4];
        }

        Dir clockwise() {
            return values()[(ordinal() + 1) % 4];
        }
    }

    private static final String[] COMPASS = {"north", "east", "south", "west"};
    private static final int[][] COMPASS_STEP = {{0, -1}, {1, 0}, {0, 1}, {-1, 0}};

    /**
     * Local {@code (p, q)} to world {@code (x, z)}. {@code q} is turned so the airlock door is on its negative side,
     * which mirrors the frame for some domes: the plan is drawn the same way round whichever side the door is on.
     */
    static final class Frame {
        final int cx;
        final int cz;
        final boolean mirrored;
        private final int ox;
        private final int oz;
        private final int sx;
        private final int sz;

        Frame(int cx, int cz, int out, boolean mirrored) {
            this.cx = cx;
            this.cz = cz;
            this.mirrored = mirrored;
            ox = COMPASS_STEP[out][0];
            oz = COMPASS_STEP[out][1];
            int side = (out + (mirrored ? 3 : 1)) % 4;
            sx = COMPASS_STEP[side][0];
            sz = COMPASS_STEP[side][1];
        }

        /** The side of the dome the door is on: the axis the door is farthest from the centre along (as CouncilSite has it). */
        static Frame of(Site site) {
            int dx = site.doorX() - site.cx();
            int dz = site.doorZ() - site.cz();
            int out = Math.abs(dx) >= Math.abs(dz) ? (dx >= 0 ? 1 : 3) : (dz >= 0 ? 2 : 0);
            Frame plain = new Frame(site.cx(), site.cz(), out, false);
            return plain.q(site.doorX(), site.doorZ()) > 0 ? new Frame(site.cx(), site.cz(), out, true) : plain;
        }

        int x(int p, int q) {
            return cx + ox * p + sx * q;
        }

        int z(int p, int q) {
            return cz + oz * p + sz * q;
        }

        int p(int x, int z) {
            return ox * (x - cx) + oz * (z - cz);
        }

        int q(int x, int z) {
            return sx * (x - cx) + sz * (z - cz);
        }

        /** The world facing of a way in the frame, as a block state names it. */
        String face(Dir dir) {
            int wx = ox * dir.dp + sx * dir.dq;
            int wz = oz * dir.dp + sz * dir.dq;
            for (int i = 0; i < 4; i++) {
                if (COMPASS_STEP[i][0] == wx && COMPASS_STEP[i][1] == wz) {
                    return COMPASS[i];
                }
            }
            throw new IllegalStateException("no facing for " + dir);
        }

        /** Which axis of the world a way in the frame runs along. */
        String axis(Dir dir) {
            int wx = ox * dir.dp + sx * dir.dq;
            return wx != 0 ? "x" : "z";
        }
    }

    // ---- the canvas a chunk (or the preview) is drawn on --------------------------------------------------

    /**
     * A box of the world that the plan draws into: a block state per cell (null where the plan says nothing) and the
     * block entity data of the cells that need it. Cells outside the glass or in the airlock tube are never drawn.
     * <p>
     * What a piece draws beside the box is kept too ({@link #beyond}) and read back like the rest, over the ground the
     * plan lays there ({@link DomeCityGround#at}). The game draws the city a chunk at a time, and a room that looks at
     * what it has already put down (a free spot, a post to hang a hook on) has to see the same thing whether its other
     * half is in this chunk or the next one: when it saw nothing there it furnished each chunk's half differently, and
     * two rooms ran into each other across the chunk border.
     */
    static final class Canvas {
        final int x0;
        final int y0;
        final int z0;
        final int sizeX;
        final int sizeY;
        final int sizeZ;
        final String[] states;
        final Map<Long, Extra> extras = new HashMap<>();
        private final Map<Long, String> beyond = new HashMap<>();
        private Plan plan;

        Canvas(int x0, int y0, int z0, int sizeX, int sizeY, int sizeZ) {
            this.x0 = x0;
            this.y0 = y0;
            this.z0 = z0;
            this.sizeX = sizeX;
            this.sizeY = sizeY;
            this.sizeZ = sizeZ;
            states = new String[sizeX * sizeY * sizeZ];
        }

        boolean contains(int x, int y, int z) {
            return x >= x0 && x < x0 + sizeX && y >= y0 && y < y0 + sizeY && z >= z0 && z < z0 + sizeZ;
        }

        private int index(int x, int y, int z) {
            return ((y - y0) * sizeZ + (z - z0)) * sizeX + (x - x0);
        }

        private boolean inHeight(int y) {
            return y >= y0 && y < y0 + sizeY;
        }

        String get(int x, int y, int z) {
            if (contains(x, y, z)) {
                return states[index(x, y, z)];
            }
            if (!inHeight(y) || plan == null || !plan.drawable(x, y, z)) {
                return null;
            }
            String drawn = beyond.get(pack(x, y, z));
            return drawn != null ? drawn : DomeCityGround.at(plan, x, y, z);
        }

        void set(int x, int y, int z, String state) {
            if (!inHeight(y) || !plan.drawable(x, y, z)) {
                return;
            }
            if (contains(x, y, z)) {
                states[index(x, y, z)] = state;
            } else {
                beyond.put(pack(x, y, z), state);
            }
        }

        void extra(int x, int y, int z, Extra extra) {
            if (contains(x, y, z) && plan.drawable(x, y, z)) {
                extras.put(pack(x, y, z), extra);
            }
        }

        static long pack(int x, int y, int z) {
            return ((long) (x & 0x3FFFFFF) << 38) | ((long) (z & 0x3FFFFFF) << 12) | (y & 0xFFF);
        }

        static int[] unpack(long packed) {
            int x = (int) (packed >> 38);
            int z = (int) (packed << 26 >> 38);
            int y = (int) (packed << 52 >> 52);
            return new int[]{x, y, z};
        }

        boolean overlapsColumns(int minX, int maxX, int minZ, int maxZ) {
            return maxX >= x0 && minX < x0 + sizeX && maxZ >= z0 && minZ < z0 + sizeZ;
        }
    }

    /** What every piece of the plan draws through: local coordinates, clipped to the canvas. */
    static final class Painter {
        final Canvas canvas;
        final Frame frame;
        final int street;

        Painter(Canvas canvas, Frame frame, int street) {
            this.canvas = canvas;
            this.frame = frame;
            this.street = street;
        }

        void put(int p, int y, int q, String state) {
            canvas.set(frame.x(p, q), y, frame.z(p, q), state);
        }

        String get(int p, int y, int q) {
            return canvas.get(frame.x(p, q), y, frame.z(p, q));
        }

        void extra(int p, int y, int q, Extra extra) {
            canvas.extra(frame.x(p, q), y, frame.z(p, q), extra);
        }

        void fill(int p0, int p1, int y0, int y1, int q0, int q1, String state) {
            for (int p = Math.min(p0, p1); p <= Math.max(p0, p1); p++) {
                for (int q = Math.min(q0, q1); q <= Math.max(q0, q1); q++) {
                    for (int y = Math.min(y0, y1); y <= Math.max(y0, y1); y++) {
                        put(p, y, q, state);
                    }
                }
            }
        }

        String face(Dir dir) {
            return frame.face(dir);
        }

        String axis(Dir dir) {
            return frame.axis(dir);
        }
    }

    // ---- the plan ------------------------------------------------------------------------------------------

    /** A rectangle of the frame, both ends inclusive. */
    record Rect(int p0, int p1, int q0, int q1) {
        static Rect of(int pa, int pb, int qa, int qb) {
            return new Rect(Math.min(pa, pb), Math.max(pa, pb), Math.min(qa, qb), Math.max(qa, qb));
        }

        boolean contains(int p, int q) {
            return p >= p0 && p <= p1 && q >= q0 && q <= q1;
        }

        boolean overlaps(Rect other, int margin) {
            return p0 - margin <= other.p1 && p1 + margin >= other.p0 && q0 - margin <= other.q1 && q1 + margin >= other.q0;
        }

        Rect grow(int by) {
            return new Rect(p0 - by, p1 + by, q0 - by, q1 + by);
        }

        int width() {
            return p1 - p0 + 1;
        }

        int depth() {
            return q1 - q0 + 1;
        }

        /** The farthest any corner is from the dome's centre, horizontally. */
        double reach() {
            double p = Math.max(Math.abs(p0), Math.abs(p1));
            double q = Math.max(Math.abs(q0), Math.abs(q1));
            return Math.hypot(p, q);
        }
    }

    /** Something the plan draws: its columns, for skipping it in a chunk it does not reach, and the drawing. */
    interface Piece {
        Rect bounds();

        void draw(Painter g);
    }

    /** The quarters, each with its own buildings, materials and things lying about. */
    enum Quarter {
        CIVIC, STORES, HOMES, GARDENS, WORKS
    }

    /**
     * A strip of ground the plan paves (streets, the plaza) or plants, in the order it is laid: later ones win. Past
     * the foot of the terraces the ground is theirs, except for the way in from the airlock, which cuts through them.
     */
    record Ground(Rect rect, String kind, boolean throughTerraces) {
        Ground(Rect rect, String kind) {
            this(rect, kind, false);
        }
    }

    static final class Plan {
        final Site site;
        final Frame frame;
        final int street;
        final double radius;
        final int doorP;
        final int doorQ;
        final int tubeQ;
        final int tubeP;
        final Rect plaza;
        /**
         * Where Council Way ends at the spire: the plaza itself when the door's line is near it, else a small square of
         * its own out in the civic ring, so a far door does not stretch the whole plaza out to it and empty that side.
         */
        final Rect spireSquare;
        final Rect hall;
        final Rect spire;
        /** The square ring road's middle line, this far out from the centre on every side. */
        final int ring;
        /** Where the terraces against the glass begin, horizontally from the centre. */
        final double terraceFrom;
        final List<Ground> grounds = new ArrayList<>();
        /** Lots of the buildings, parks and tanks: the canal and the terraces keep off them. */
        final List<Rect> lots = new ArrayList<>();
        final List<DomeCityTerraces.Stair> stairs = new ArrayList<>();
        final List<DomeCityBridges.Bridge> bridges = new ArrayList<>();
        final List<Piece> pieces = new ArrayList<>();
        final List<DomeCityBuildings.Building> buildings = new ArrayList<>();
        /** Where things of interest are, by name, for the tests and the preview. */
        final Map<String, int[]> landmarks = new HashMap<>();
        final long seed;

        Plan(Site site) {
            this.site = site;
            frame = Frame.of(site);
            street = site.cy();
            radius = site.radius();
            doorP = frame.p(site.doorX(), site.doorZ());
            doorQ = frame.q(site.doorX(), site.doorZ());
            tubeQ = frame.q(site.gridX(), site.gridZ());
            tubeP = frame.p(site.gridX(), site.gridZ());
            seed = ((long) site.cx() * 341873128712L) ^ ((long) site.cz() * 132897987541L) ^ Double.doubleToLongBits(site.radius());
            int half = (int) Math.round(radius * 0.27);
            int low = Math.min(-half, doorQ - SPIRE_SQUARE_HALF);
            boolean apart = -half - low > MAX_PLAZA_STRETCH;
            plaza = new Rect(-half, half, apart ? -half : low, half);
            spireSquare = apart ? new Rect(-SPIRE_SQUARE_HALF, SPIRE_SQUARE_HALF, doorQ - SPIRE_SQUARE_HALF, doorQ + SPIRE_SQUARE_HALF) : plaza;
            hall = new Rect(-9, 9, -9, 9);
            spire = new Rect(-3, 3, doorQ - 3, doorQ + 3);
            ring = (int) Math.round(radius * 0.53);
            terraceFrom = radius - DomeCityTerraces.DEPTH;
        }

        /** The radius inside the glass at a height over the street, or 0 above the dome. */
        double insideAt(int y) {
            double dy = y - site.cy();
            double sq = radius * radius - dy * dy;
            return sq <= 0 ? 0 : Math.sqrt(sq);
        }

        /** The highest y a block may be at over a column this far from the centre, a margin under the glass. */
        int ceilingAt(double reach) {
            double inner = radius - GLASS_MARGIN;
            double sq = inner * inner - reach * reach;
            return sq <= 0 ? street : site.cy() + (int) Math.floor(Math.sqrt(sq));
        }

        /** Whether a cell is the plan's to draw: inside the glass, clear of it, and not the airlock tube. */
        boolean drawable(int x, int y, int z) {
            double dx = x - site.cx();
            double dy = y - site.cy();
            double dz = z - site.cz();
            if (dx * dx + dy * dy + dz * dz > (radius - 1.0) * (radius - 1.0)) {
                return false;
            }
            int p = frame.p(x, z);
            int q = frame.q(x, z);
            return !(y >= street - 1 && y <= street + 4 && Math.abs(q - doorQ) <= 1 && p > doorP - AIRLOCK_DEPTH && p <= doorP + 1);
        }

        /** The airlock tube's last cell inwards: the street starts one in from it. */
        int mouthP() {
            return doorP - AIRLOCK_DEPTH;
        }

        String groundAt(int p, int q) {
            boolean terraced = Math.hypot(p, q) >= terraceFrom;
            String kind = null;
            for (Ground ground : grounds) {
                if (ground.rect().contains(p, q) && (!terraced || ground.throughTerraces())) {
                    kind = ground.kind();
                }
            }
            return kind;
        }

        /** Whether a column is part of a lot, grown by a margin. */
        boolean onLot(int p, int q, int margin) {
            for (Rect lot : lots) {
                if (lot.grow(margin).contains(p, q)) {
                    return true;
                }
            }
            return false;
        }

        SplittableRandom random(long salt) {
            return new SplittableRandom(seed * 0x9E3779B97F4A7C15L + salt * 0xBF58476D1CE4E5B9L);
        }

        /** Draws every piece of the plan that reaches the canvas, ground first. */
        void draw(Canvas canvas) {
            canvas.plan = this;
            Painter g = new Painter(canvas, frame, street);
            DomeCityGround.draw(this, g);
            for (Piece piece : pieces) {
                Rect b = piece.bounds();
                int[] xs = {frame.x(b.p0(), b.q0()), frame.x(b.p1(), b.q1())};
                int[] zs = {frame.z(b.p0(), b.q0()), frame.z(b.p1(), b.q1())};
                if (canvas.overlapsColumns(Math.min(xs[0], xs[1]) - 1, Math.max(xs[0], xs[1]) + 1,
                        Math.min(zs[0], zs[1]) - 1, Math.max(zs[0], zs[1]) + 1)) {
                    piece.draw(g);
                }
            }
            DomeCityGround.light(this, g);
        }
    }

    private DomeCity() {
    }

    /** The plan of the city for a dome. */
    static Plan plan(Site site) {
        Plan plan = new Plan(site);
        DomeCityLayout.lay(plan);
        return plan;
    }

    /** A canvas holding a whole dome, from the ground the plan rebuilds to the top of the glass. */
    static Canvas wholeDome(Site site) {
        int r = (int) Math.ceil(site.radius()) + 1;
        return new Canvas(site.cx() - r, site.cy() - GROUND_DEPTH, site.cz() - r, 2 * r + 1, GROUND_DEPTH + r + 1, 2 * r + 1);
    }
}
