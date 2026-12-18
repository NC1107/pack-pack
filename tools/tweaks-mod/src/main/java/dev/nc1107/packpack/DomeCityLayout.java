package dev.nc1107.packpack;

import dev.nc1107.packpack.DomeCity.Dir;
import dev.nc1107.packpack.DomeCity.Ground;
import dev.nc1107.packpack.DomeCity.Plan;
import dev.nc1107.packpack.DomeCity.Quarter;
import dev.nc1107.packpack.DomeCity.Rect;
import dev.nc1107.packpack.DomeCityBridges.Bridge;
import dev.nc1107.packpack.DomeCityBuildings.Building;
import dev.nc1107.packpack.DomeCityBuildings.Kind;
import dev.nc1107.packpack.DomeCityBuildings.Opening;
import java.util.ArrayList;
import java.util.List;
import java.util.SplittableRandom;

/**
 * Where the streets, the districts and the buildings of the first dome's city go (see {@link DomeCity}).
 * <p>
 * The plan fills the dome's floor in rings. In the middle the council hall carries the council tower on its roof,
 * with the plaza round it: kelp tanks, the fountain pool, market stalls. A ring of civic towers four to eight storeys
 * high stands round the plaza, and a square ring road runs round them. Past the ring road the districts (stores by the
 * airlock, homes, gardens, the works) fill the ground out to a canal, and past the canal the ground steps up against
 * the glass in planted terraces, where nothing could be built under the curve.
 * <p>
 * Council Way runs in from the airlock to the plaza, and an avenue runs out of the plaza on each of the other three
 * sides to a stair up the terraces. Where an avenue (or Council Way) leaves the plaza, two of the civic towers flank
 * it and a gate bridge joins them over it, on the walkway storey ({@link DomeCity#WALK_STOREY}). Bridges from the hall's
 * roof cross the plaza to the gates, and skyways join neighbouring towers, so the upper walk goes round the centre.
 */
final class DomeCityLayout {

    static final int ROAD_HALF = 2;
    static final int WALK = 2;
    /** Blocks either side of a tube line that Lost Cities' tube takes, kept as it built them where a tube is. */
    static final int TUBE_HALF = 7;
    /** Half the width of an avenue: its road and a walk either side. */
    static final int AVENUE_HALF = ROAD_HALF + WALK;
    static final int GATE_WIDTH = 9;
    /** The shallowest a gate tower goes: room for its ladder, a skyway door at its middle and a room either side. */
    static final int MIN_TOWER_DEPTH = 5;
    /** The deepest a building's lot goes from its street. */
    static final int MAX_DEPTH = 11;
    /** Blocks the outer districts keep from the terraces' foot: the canal and a strip of lawn either side of it. */
    static final int TERRACE_CLEARANCE = 4;
    /** The smallest greenhouse that has room for its beds, its path and its dressing. */
    static final int GREENHOUSE_SIZE = 7;
    static final int YARD_SIZE = 11;

    private DomeCityLayout() {
    }

    /** The band of the civic towers on one side of the plaza and the way its buildings front. */
    private record Band(Rect rect, Dir front) {
    }

    static void lay(Plan plan) {
        int r = (int) Math.floor(plan.radius);
        Rect plaza = plan.plaza;
        int ring = plan.ring;
        int outer = ring + ROAD_HALF + WALK;

        Rect square = plan.spireSquare;
        Rect way = Rect.of(square.p1() + 1, r, plan.doorQ - AVENUE_HALF, plan.doorQ + AVENUE_HALF);
        Rect forecourt = Rect.of(plan.mouthP() - 6, r, plan.doorQ - 6, plan.doorQ + 6);
        List<Rect> avenues = List.of(Rect.of(-r, plaza.p0() - 1, -AVENUE_HALF, AVENUE_HALF),
                Rect.of(-AVENUE_HALF, AVENUE_HALF, plaza.q1() + 1, r), Rect.of(-AVENUE_HALF, AVENUE_HALF, -r, plaza.q0() - 1));
        List<Dir> avenueWays = List.of(Dir.IN, Dir.SIDE, Dir.BACK);

        // Walks first, then the roads over them, so every road runs on through the crossings.
        for (int sign : new int[]{-1, 1}) {
            plan.grounds.add(new Ground(Rect.of(sign * (ring - ROAD_HALF - WALK), sign * outer, -outer, outer), "walk"));
            plan.grounds.add(new Ground(Rect.of(-outer, outer, sign * (ring - ROAD_HALF - WALK), sign * outer), "walk"));
        }
        plan.grounds.add(new Ground(plaza.grow(WALK + 1), "walk"));
        for (Rect avenue : avenues) {
            plan.grounds.add(new Ground(avenue, "walk"));
        }
        for (int sign : new int[]{-1, 1}) {
            plan.grounds.add(new Ground(Rect.of(sign * (ring - ROAD_HALF), sign * (ring + ROAD_HALF), -ring - ROAD_HALF, ring + ROAD_HALF), "road"));
            plan.grounds.add(new Ground(Rect.of(-ring - ROAD_HALF, ring + ROAD_HALF, sign * (ring - ROAD_HALF), sign * (ring + ROAD_HALF)), "road"));
        }
        for (int i = 0; i < avenues.size(); i++) {
            Rect avenue = avenues.get(i);
            boolean alongP = avenueWays.get(i) == Dir.IN;
            plan.grounds.add(new Ground(alongP ? Rect.of(avenue.p0(), avenue.p1(), -ROAD_HALF, ROAD_HALF)
                    : Rect.of(-ROAD_HALF, ROAD_HALF, avenue.q0(), avenue.q1()), "road"));
        }
        plan.grounds.add(new Ground(plaza, "plaza"));
        if (square != plaza) {
            plan.grounds.add(new Ground(square.grow(WALK + 1), "walk"));
            plan.grounds.add(new Ground(square, "plaza"));
        }
        // Council Way and the forecourt in front of the airlock, the first thing a player stands on: they cut through the terraces.
        plan.grounds.add(new Ground(way, "walk", true));
        plan.grounds.add(new Ground(Rect.of(square.p1() + 1, r, plan.doorQ - ROAD_HALF, plan.doorQ + ROAD_HALF), "way", true));
        plan.grounds.add(new Ground(forecourt, "forecourt", true));
        plan.landmarks.put("airlock_mouth", new int[]{plan.mouthP(), plan.doorQ});

        List<Rect> keepClear = new ArrayList<>(List.of(way.grow(1), plaza.grow(WALK + 1), square.grow(WALK + 1), forecourt.grow(1)));
        for (Rect avenue : avenues) {
            keepClear.add(avenue.grow(1));
        }
        for (int sign : new int[]{-1, 1}) {
            keepClear.add(Rect.of(sign * (ring - ROAD_HALF - WALK), sign * outer, -outer, outer));
            keepClear.add(Rect.of(-outer, outer, sign * (ring - ROAD_HALF - WALK), sign * outer));
        }

        civicCentre(plan);
        plazaTanks(plan, keepClear);
        int inner = plaza.p1() + WALK + 2;
        int innerQ = plaza.q1() + WALK + 2;
        int innerQLow = plaza.q0() - WALK - 2;
        int innerP0 = plaza.p0() - WALK - 2;
        int ringIn = ring - ROAD_HALF - WALK - 1;
        int ringOut = outer + 1;
        List<Band> bands = List.of(new Band(Rect.of(inner, ringIn, -ringIn, ringIn), Dir.IN),
                new Band(Rect.of(innerP0, -ringIn, -ringIn, ringIn), Dir.OUT),
                new Band(Rect.of(innerP0 + 1, inner - 1, innerQ, ringIn), Dir.BACK),
                new Band(Rect.of(innerP0 + 1, inner - 1, innerQLow, -ringIn), Dir.SIDE));
        // The gates first, so the towers either side of each avenue are the tallest of the ring.
        gate(plan, keepClear, bands.get(0), plan.doorQ);
        gate(plan, keepClear, bands.get(1), 0);
        gate(plan, keepClear, bands.get(2), 0);
        gate(plan, keepClear, bands.get(3), 0);
        anchor(plan, keepClear, bands.get(0));
        for (Band band : bands) {
            if (band.rect().width() >= 5 && band.rect().depth() >= 5) {
                row(plan, keepClear, band.rect(), band.front(), true);
            }
        }
        worksYard(plan, keepClear, ringOut);
        // The districts: from the square ring out to the canal, facing the ring.
        row(plan, keepClear, Rect.of(ringOut, r, -outer, outer), Dir.IN, false);
        row(plan, keepClear, Rect.of(-ringOut, -r, -outer, outer), Dir.OUT, false);
        row(plan, keepClear, Rect.of(-ringOut + 1, ringOut - 1, ringOut, r), Dir.BACK, false);
        row(plan, keepClear, Rect.of(-ringOut + 1, ringOut - 1, -ringOut, -r), Dir.SIDE, false);

        skyways(plan);
        for (Dir dir : Dir.values()) {
            hallBridge(plan, dir);
        }
        for (Bridge bridge : plan.bridges) {
            plan.pieces.add(bridge);
        }
        stairs(plan, avenues, avenueWays);
        plan.pieces.add(new DomeCityTerraces.Piece(plan));
        plan.pieces.add(new DomeCityParks.Grove(plan));

        storyPlaces(plan);
        DomeCityProps.lay(plan);
    }

    /** The hall in the middle with the council tower on its roof, the spire on Council Way's line and the walk between them. */
    private static void civicCentre(Plan plan) {
        plan.pieces.add(new DomeCityCivic.Hall(plan));
        plan.pieces.add(new DomeCityTower(plan));
        plan.pieces.add(new DomeCityCivic.Spire(plan));
        plan.lots.add(plan.hall);
        plan.landmarks.put("council_hall", new int[]{0, 0});
        plan.landmarks.put("council_records", new int[]{DomeCityCivic.Hall.HALF - 1, 0});
        plan.landmarks.put("council_tower", new int[]{0, 0});
        plan.landmarks.put("spire", new int[]{0, plan.doorQ});
    }

    /**
     * Kelp tanks on the plaza, a pair either side of the avenues out of it on the hall's far and clockwise sides,
     * where the market and the fountain on the airlock side leave the paving free.
     */
    private static void plazaTanks(Plan plan, List<Rect> keepClear) {
        int edge = DomeCityCivic.Hall.HALF + 3;
        int[][] corners = {{-edge - DomeCityParks.TANK + 1, -AVENUE_HALF - 1 - DomeCityParks.TANK}, {-edge - DomeCityParks.TANK + 1, AVENUE_HALF + 2},
                {-AVENUE_HALF - 1 - DomeCityParks.TANK, edge}, {AVENUE_HALF + 2, edge}};
        int tanks = 0;
        for (int[] c : corners) {
            Rect rect = new Rect(c[0], c[0] + DomeCityParks.TANK - 1, c[1], c[1] + DomeCityParks.TANK - 1);
            if (!plan.plaza.grow(-1).contains(rect.p0(), rect.q0()) || !plan.plaza.grow(-1).contains(rect.p1(), rect.q1())
                    || rect.overlaps(plan.spire, 2) || DomeCityProps.underTree(plan, rect.p0(), rect.q0())) {
                continue;
            }
            plan.pieces.add(new DomeCityParks.KelpTank(plan, rect.p0(), rect.q0()));
            plan.lots.add(rect);
            tanks++;
        }
        plan.landmarks.put("kelp_tanks", new int[]{tanks});
    }

    /**
     * Two civic towers either side of an avenue where it leaves the plaza, joined over it by a gate bridge on the
     * walkway storey. {@code centre} is the avenue's middle line across the band.
     */
    private static void gate(Plan plan, List<Rect> keepClear, Band band, int centre) {
        Rect b = band.rect();
        Dir front = band.front();
        boolean alongQ = front == Dir.IN || front == Dir.OUT;
        int depth = Math.min(MAX_DEPTH, (alongQ ? b.width() : b.depth()) - 1);
        if (depth < MIN_TOWER_DEPTH) {
            return;
        }
        int near = alongQ ? (front == Dir.IN ? b.p0() : b.p1()) : (front == Dir.BACK ? b.q0() : b.q1());
        int step = front == Dir.IN || front == Dir.BACK ? 1 : -1;
        // The same frontage line as the row's other buildings, one in from the band's edge.
        int d0 = near + step;
        int d1 = near + step * depth;
        int lowEnd = centre - AVENUE_HALF - 2;
        int highStart = centre + AVENUE_HALF + 2;
        int width = GATE_WIDTH;
        // On Council Way the tower on the hall's side widens to reach the hall's bridge line, where that is near.
        int highWidth = front == Dir.IN && centre < 0 && 3 - highStart + 1 > width && 3 - highStart + 1 <= width + 6 ? 3 - highStart + 1 : width;
        Rect low = alongQ ? Rect.of(d0, d1, lowEnd - width + 1, lowEnd) : Rect.of(lowEnd - width + 1, lowEnd, d0, d1);
        Rect high = alongQ ? Rect.of(d0, d1, highStart, highStart + highWidth - 1) : Rect.of(highStart, highStart + highWidth - 1, d0, d1);
        SplittableRandom random = plan.random(centre * 131L + front.ordinal() * 7L + 5);
        Building a = tower(plan, keepClear, low, front, random);
        Building c = tower(plan, keepClear, high, front, random);
        if (a == null || c == null) {
            return;
        }
        for (Building t : List.of(a, c)) {
            plan.buildings.add(t);
            plan.pieces.add(t);
            plan.lots.add(t.rect);
            keepClear.add(t.rect);
        }
        int mid = (d0 + d1) / 2;
        int y = plan.street + DomeCity.WALK_STOREY * DomeCity.STOREY;
        if (alongQ) {
            plan.bridges.add(new Bridge(plan, Rect.of(mid - 1, mid + 1, lowEnd + 1, highStart - 1), Dir.SIDE, y));
            a.openings.add(new Opening(DomeCity.WALK_STOREY, mid, lowEnd, Dir.SIDE));
            c.openings.add(new Opening(DomeCity.WALK_STOREY, mid, highStart, Dir.BACK));
        } else {
            plan.bridges.add(new Bridge(plan, Rect.of(lowEnd + 1, highStart - 1, mid - 1, mid + 1), Dir.OUT, y));
            a.openings.add(new Opening(DomeCity.WALK_STOREY, lowEnd, mid, Dir.OUT));
            c.openings.add(new Opening(DomeCity.WALK_STOREY, highStart, mid, Dir.IN));
        }
    }

    /** A tall civic tower on a lot, or null where the lot is taken or the glass leaves no room over the walkway storey. */
    private static Building tower(Plan plan, List<Rect> keepClear, Rect rect, Dir front, SplittableRandom random) {
        for (Rect clear : keepClear) {
            if (clear.overlaps(rect, 0)) {
                return null;
            }
        }
        if (rect.reach() > plan.radius - 4) {
            return null;
        }
        int fits = (plan.ceilingAt(rect.reach()) - plan.street - 2) / DomeCity.STOREY;
        int floors = Math.min(fits, 5 + random.nextInt(3));
        if (floors <= DomeCity.WALK_STOREY) {
            return null;
        }
        return new Building(plan, rect, front, floors, Quarter.CIVIC, random.nextInt(3) == 0 ? Kind.ARCHIVE : Kind.OFFICE, random.nextLong());
    }

    /**
     * A tower on the hall's line on the airlock side, where no avenue leaves the plaza, so the hall's bridge that way
     * has a building to land on. Left out when Council Way or its gate is there already.
     */
    private static void anchor(Plan plan, List<Rect> keepClear, Band band) {
        Rect b = band.rect();
        int depth = Math.min(MAX_DEPTH, b.width() - 1);
        if (depth < MIN_TOWER_DEPTH) {
            return;
        }
        Building t = null;
        for (int shift : new int[]{0, 1, -1, 2, -2}) {
            Rect rect = Rect.of(b.p0() + 1, b.p0() + depth, -GATE_WIDTH / 2 + shift, GATE_WIDTH / 2 + shift);
            t = t != null ? t : tower(plan, keepClear, rect, band.front(), plan.random(977 + shift));
        }
        if (t == null) {
            return;
        }
        plan.buildings.add(t);
        plan.pieces.add(t);
        plan.lots.add(t.rect);
        keepClear.add(t.rect);
    }

    /**
     * Fills a band with lots fronting one way, left to right along it, skipping the streets that cross it. A lot is as
     * deep as the band (up to {@link #MAX_DEPTH}) where the glass allows, shallower where it curves in, and left out
     * when not even one storey fits under the glass. In the districts some lots are pocket parks, most of them in the
     * gardens, and so are some of the civic band's corners.
     */
    private static void row(Plan plan, List<Rect> keepClear, Rect band, Dir front, boolean civic) {
        boolean alongQ = front == Dir.IN || front == Dir.OUT;
        int from = alongQ ? band.q0() : band.p0();
        int to = alongQ ? band.q1() : band.p1();
        int depthFrom = alongQ ? (front == Dir.IN ? band.p0() : band.p1()) : (front == Dir.BACK ? band.q0() : band.q1());
        int depthStep = front == Dir.IN || front == Dir.BACK ? 1 : -1;
        int bandDepth = alongQ ? band.width() : band.depth();
        SplittableRandom random = plan.random(band.p0() * 31L + band.q0() * 17L + front.ordinal());
        double limit = civic ? plan.radius - 4 : plan.terraceFrom - TERRACE_CLEARANCE;
        int at = from + 1;
        while (at <= to) {
            int width = 7 + random.nextInt(civic ? 5 : 6);
            Building placed = null;
            for (int depth = Math.min(MAX_DEPTH, bandDepth - 1); depth >= 5 && placed == null; depth -= 2) {
                for (int w = width; w >= 6 && placed == null; w -= 2) {
                    int a0 = depthFrom + depthStep;
                    int a1 = depthFrom + depthStep * depth;
                    Rect rect = alongQ ? Rect.of(a0, a1, at, at + w - 1) : Rect.of(at, at + w - 1, a0, a1);
                    if ((alongQ ? rect.q1() : rect.p1()) > to) {
                        continue;
                    }
                    placed = fit(plan, keepClear, rect, front, civic, limit, random);
                }
            }
            if (placed == null) {
                at += 2;
                continue;
            }
            Rect rect = placed.rect;
            if (parkHere(plan, placed, civic, random)) {
                plan.pieces.add(new DomeCityParks.Park(plan, rect, front, random.nextLong()));
            } else {
                plan.buildings.add(placed);
                plan.pieces.add(placed);
            }
            plan.lots.add(rect);
            keepClear.add(rect);
            at = (alongQ ? rect.q1() : rect.p1()) + 2 + random.nextInt(2);
        }
    }

    private static boolean parkHere(Plan plan, Building lot, boolean civic, SplittableRandom random) {
        Rect r = lot.rect;
        if (r.width() < 7 || r.depth() < 7) {
            return false;
        }
        int roll = random.nextInt(10);
        if (civic) {
            int corner = plan.plaza.p1() + WALK + 2;
            boolean inCorner = Math.min(Math.abs(r.p0()), Math.abs(r.p1())) >= corner && Math.min(Math.abs(r.q0()), Math.abs(r.q1())) >= corner;
            return inCorner && roll < 5;
        }
        return lot.quarter == Quarter.GARDENS ? roll < 4 : roll < 1;
    }

    private static Building fit(Plan plan, List<Rect> keepClear, Rect rect, Dir front, boolean civic, double limit, SplittableRandom random) {
        for (Rect clear : keepClear) {
            if (clear.overlaps(rect, 0)) {
                return null;
            }
        }
        double reach = rect.reach();
        if (reach > limit) {
            return null;
        }
        int roomUnder = plan.ceilingAt(reach) - plan.street - 2;
        int fits = roomUnder / DomeCity.STOREY;
        if (fits < 1) {
            return null;
        }
        int wanted = civic ? 4 + random.nextInt(4) : 2 + random.nextInt(3);
        int floors = Math.max(1, Math.min(wanted, fits));
        Quarter quarter = civic ? Quarter.CIVIC : quarterOf(plan, rect);
        Kind kind = kindFor(quarter, floors, random);
        if (kind == Kind.GREENHOUSE && Math.min(rect.width(), rect.depth()) < GREENHOUSE_SIZE) {
            kind = Kind.HOME;
        }
        return new Building(plan, rect, front, floors, quarter, kind, random.nextLong());
    }

    /**
     * The works yard: open, level, dry paving a player can build the steam age on, on the works side of the far
     * avenue. It is a lot of its own, placed before the districts fill up, because a yard has to be big
     * ({@link #YARD_SIZE} square) and no ordinary lot is. It may reach closer to the canal than a building, being flat.
     */
    private static void worksYard(Plan plan, List<Rect> keepClear, int ringOut) {
        // The canal gives way round the yard's corners where they reach into its ring.
        double limit = plan.terraceFrom - 2;
        int near = ringOut + 1;
        int far = near + YARD_SIZE - 1;
        for (int shift = 0; shift <= 12; shift++) {
            int side = AVENUE_HALF + 2 + shift;
            List<Building> tries = List.of(
                    new Building(plan, Rect.of(-near, -far, -side, -side - YARD_SIZE + 1), Dir.OUT, 1, Quarter.WORKS, Kind.YARD, 0),
                    new Building(plan, Rect.of(-side, -side - YARD_SIZE + 1, -near, -far), Dir.SIDE, 1, Quarter.WORKS, Kind.YARD, 0));
            for (Building yard : tries) {
                boolean clear = yard.rect.reach() <= limit;
                for (Rect other : keepClear) {
                    clear &= !other.overlaps(yard.rect, 0);
                }
                if (clear) {
                    Building placed = new Building(plan, yard.rect, yard.front, 1, Quarter.WORKS, Kind.YARD, plan.random(4049).nextLong());
                    placed.role = "yard";
                    plan.buildings.add(placed);
                    plan.pieces.add(placed);
                    plan.lots.add(placed.rect);
                    keepClear.add(placed.rect);
                    plan.landmarks.put("works_yard", placed.centre());
                    return;
                }
            }
        }
    }

    /**
     * Short skyways on the walkway storey between neighbouring civic towers of a row, across the alley between them,
     * at the middle of the depth they share and clear of either tower's ladder.
     */
    private static void skyways(Plan plan) {
        int y = plan.street + DomeCity.WALK_STOREY * DomeCity.STOREY;
        for (Building a : plan.buildings) {
            for (Building b : plan.buildings) {
                if (a == b || a.quarter != Quarter.CIVIC || b.quarter != Quarter.CIVIC || a.front != b.front
                        || a.floors <= DomeCity.WALK_STOREY || b.floors <= DomeCity.WALK_STOREY) {
                    continue;
                }
                boolean alongQ = a.front == Dir.IN || a.front == Dir.OUT;
                int aEnd = alongQ ? a.rect.q1() : a.rect.p1();
                int bStart = alongQ ? b.rect.q0() : b.rect.p0();
                int gap = bStart - aEnd - 1;
                if (gap < 1 || gap > 3) {
                    continue;
                }
                int lo = alongQ ? Math.max(a.rect.p0(), b.rect.p0()) : Math.max(a.rect.q0(), b.rect.q0());
                int hi = alongQ ? Math.min(a.rect.p1(), b.rect.p1()) : Math.min(a.rect.q1(), b.rect.q1());
                Integer mid = null;
                for (int offset = 0; offset <= (hi - lo) / 2 && mid == null; offset++) {
                    for (int m : new int[]{(lo + hi) / 2 - offset, (lo + hi) / 2 + offset}) {
                        if (mid == null && m >= lo + 2 && m <= hi - 2 && clearOfLadder(a, alongQ, m, aEnd, -1)
                                && clearOfLadder(b, alongQ, m, bStart, 1)) {
                            mid = m;
                        }
                    }
                }
                if (mid == null) {
                    continue;
                }
                Rect deck = alongQ ? Rect.of(mid - 1, mid + 1, aEnd + 1, bStart - 1) : Rect.of(aEnd + 1, bStart - 1, mid - 1, mid + 1);
                Rect span = deck.grow(1);
                boolean free = true;
                for (Building other : plan.buildings) {
                    free &= other == a || other == b || !other.rect.overlaps(span, 0);
                }
                for (Bridge bridge : plan.bridges) {
                    free &= !bridge.bounds().overlaps(span, 0);
                }
                if (!free) {
                    continue;
                }
                plan.bridges.add(new Bridge(plan, deck, alongQ ? Dir.SIDE : Dir.OUT, y));
                if (alongQ) {
                    a.openings.add(new Opening(DomeCity.WALK_STOREY, mid, aEnd, Dir.SIDE));
                    b.openings.add(new Opening(DomeCity.WALK_STOREY, mid, bStart, Dir.BACK));
                } else {
                    a.openings.add(new Opening(DomeCity.WALK_STOREY, aEnd, mid, Dir.OUT));
                    b.openings.add(new Opening(DomeCity.WALK_STOREY, bStart, mid, Dir.IN));
                }
            }
        }
    }

    /** Whether the cell inside a wall door is clear of the building's ladder and the cell in front of it. */
    private static boolean clearOfLadder(Building b, boolean alongQ, int along, int wall, int inward) {
        int p = alongQ ? along : wall + inward;
        int q = alongQ ? wall + inward : along;
        int[] ladder = b.ladder();
        return Math.abs(p - ladder[0]) + Math.abs(q - ladder[1]) >= 2;
    }

    /**
     * A bridge from the hall's roof straight out across the plaza on the hall's middle line, to the gate bridge or the
     * tower it meets first. Left out where the spire stands in the way or nothing tall enough is there to land on.
     */
    private static void hallBridge(Plan plan, Dir dir) {
        int y = plan.street + DomeCity.WALK_STOREY * DomeCity.STOREY;
        Dir across = dir.clockwise();
        int start = DomeCityCivic.Hall.HALF + 1;
        for (int k = start; k <= plan.ring; k++) {
            int p = dir.dp * k;
            int q = dir.dq * k;
            if (plan.spire.grow(2).contains(p, q)) {
                return;
            }
            for (Bridge other : plan.bridges) {
                if (other.deck.contains(p, q)) {
                    if (k - 1 >= start) {
                        add(plan, dir, across, start, k - 1, y);
                    }
                    return;
                }
            }
            Building hit = null;
            for (int c = -2; c <= 2 && hit == null; c++) {
                for (Building b : plan.buildings) {
                    if (b.rect.contains(p + across.dp * c, q + across.dq * c)) {
                        hit = b;
                    }
                }
            }
            if (hit == null) {
                continue;
            }
            // The deck lands square on the wall: the wall spans the railings, and the door is clear of the ladder.
            boolean square = hit.rect.contains(p - across.dp * 2, q - across.dq * 2) && hit.rect.contains(p + across.dp * 2, q + across.dq * 2)
                    && !hit.rect.contains(p - dir.dp, q - dir.dq);
            int[] ladder = hit.ladder();
            boolean clear = Math.abs(p + dir.dp - ladder[0]) + Math.abs(q + dir.dq - ladder[1]) >= 2;
            if (square && clear && hit.floors > DomeCity.WALK_STOREY && k - 1 >= start) {
                add(plan, dir, across, start, k - 1, y);
                hit.openings.add(new Opening(DomeCity.WALK_STOREY, p, q, dir.opposite()));
            }
            return;
        }
    }

    private static void add(Plan plan, Dir dir, Dir across, int from, int to, int y) {
        int p0 = dir.dp * from - across.dp;
        int q0 = dir.dq * from - across.dq;
        int p1 = dir.dp * to + across.dp;
        int q1 = dir.dq * to + across.dq;
        plan.bridges.add(new Bridge(plan, Rect.of(p0, p1, q0, q1), dir, y));
        plan.landmarks.put("bridge_" + dir.name().toLowerCase(java.util.Locale.ROOT), new int[]{dir.dp * to, dir.dq * to, y + 1});
    }

    /** Stairs up the terraces at the end of each avenue and either side of the airlock's forecourt. */
    private static void stairs(Plan plan, List<Rect> avenues, List<Dir> ways) {
        int r = (int) Math.ceil(plan.radius);
        int foot = (int) Math.floor(plan.terraceFrom) - TERRACE_CLEARANCE;
        for (int i = 0; i < avenues.size(); i++) {
            Dir up = ways.get(i);
            Rect strip = switch (up) {
                case IN -> Rect.of(-r, -foot, -ROAD_HALF, ROAD_HALF);
                case SIDE -> Rect.of(-ROAD_HALF, ROAD_HALF, foot, r);
                default -> Rect.of(-ROAD_HALF, ROAD_HALF, -r, -foot);
            };
            plan.stairs.add(new DomeCityTerraces.Stair(strip, up));
        }
        for (int side : new int[]{-1, 1}) {
            int q0 = plan.doorQ + side * 7;
            int q1 = plan.doorQ + side * 9;
            double inward = Math.max(Math.abs(q0), Math.abs(q1));
            int p0 = (int) Math.floor(Math.sqrt(Math.max(0, foot * (double) foot - inward * inward)));
            plan.stairs.add(new DomeCityTerraces.Stair(Rect.of(p0, r, q0, q1), Dir.OUT));
        }
        plan.landmarks.put("stairs", new int[]{plan.stairs.size()});
    }

    static Quarter quarterOf(Plan plan, Rect rect) {
        double p = (rect.p0() + rect.p1()) / 2.0;
        double q = (rect.q0() + rect.q1()) / 2.0;
        double angle = Math.toDegrees(Math.atan2(q, p));
        if (angle >= -45 && angle <= 45) {
            return q > plan.doorQ ? Quarter.STORES : Quarter.HOMES;
        }
        if (angle > 45 && angle < 135) {
            return p > 0 ? Quarter.HOMES : Quarter.GARDENS;
        }
        if (angle < -45 && angle > -135) {
            return p > 0 ? Quarter.HOMES : Quarter.WORKS;
        }
        return q > 0 ? Quarter.GARDENS : Quarter.WORKS;
    }

    private static Kind kindFor(Quarter quarter, int floors, SplittableRandom random) {
        return switch (quarter) {
            case CIVIC -> random.nextInt(3) == 0 ? Kind.ARCHIVE : Kind.OFFICE;
            case STORES -> floors == 1 || random.nextBoolean() ? Kind.DEPOT : Kind.OFFICE;
            case HOMES -> Kind.HOME;
            case GARDENS -> floors <= 1 || random.nextInt(3) > 0 ? Kind.GREENHOUSE : Kind.HOME;
            case WORKS -> random.nextBoolean() ? Kind.WORKSHOP : Kind.PUMPHOUSE;
        };
    }

    /**
     * The places the city's story and loot sit in, picked from the buildings once they are placed: the depot nearest
     * the airlock, the clinic and the archive on the plaza, a home, the workshop, and a works yard of open, dry,
     * level ground where a player can build (the steam age wants one).
     */
    private static void storyPlaces(Plan plan) {
        Building depot = orConverted(plan, nearest(plan, Kind.DEPOT, plan.mouthP(), plan.doorQ), Quarter.STORES, Kind.DEPOT, plan.mouthP(), plan.doorQ);
        if (depot != null) {
            depot.role = "depot";
            plan.landmarks.put("depot", depot.centre());
        }
        Building clinic = nearest(plan, Kind.OFFICE, -plan.plaza.p0(), plan.plaza.q1() + 10);
        if (clinic != null) {
            clinic.role = "clinic";
            clinic.kind = Kind.CLINIC;
            plan.landmarks.put("clinic", clinic.centre());
        }
        Building archive = nearest(plan, Kind.ARCHIVE, 0, plan.plaza.q0() - 10);
        if (archive != null) {
            archive.role = "archive";
            plan.landmarks.put("archive", archive.centre());
        }
        Building home = nearest(plan, Kind.HOME, plan.mouthP() - 10, plan.doorQ - 15);
        if (home != null) {
            home.role = "home";
            plan.landmarks.put("home", home.centre());
        }
        Building workshop = orConverted(plan, nearest(plan, Kind.WORKSHOP, -plan.radius, -plan.radius), Quarter.WORKS, Kind.WORKSHOP,
                -plan.radius, -plan.radius);
        if (workshop != null) {
            workshop.role = "workshop";
            plan.landmarks.put("workshop", workshop.centre());
        }
        Building yard = plan.buildings.stream().filter(b -> "yard".equals(b.role)).findFirst().orElse(null);
        for (DomeCity.Quarter quarter : List.of(Quarter.WORKS, Quarter.GARDENS, Quarter.HOMES)) {
            if (yard != null) {
                break;
            }
            for (Building building : plan.buildings) {
                if (building.quarter == quarter && building.role == null
                        && building.rect.width() >= 6 && building.rect.depth() >= 6
                        && (yard == null || building.rect.width() * building.rect.depth() > yard.rect.width() * yard.rect.depth())) {
                    yard = building;
                }
            }
        }
        if (yard != null) {
            yard.kind = Kind.YARD;
            yard.role = "yard";
            plan.landmarks.put("works_yard", yard.centre());
        }
        if (plan.buildings.stream().noneMatch(b -> b.kind == Kind.GREENHOUSE)) {
            plan.buildings.stream()
                    .filter(b -> b.role == null && b.quarter != Quarter.CIVIC && Math.min(b.rect.width(), b.rect.depth()) >= GREENHOUSE_SIZE)
                    .min(java.util.Comparator.comparingInt((Building b) -> b.quarter == Quarter.GARDENS ? 0 : 1)
                            .thenComparingInt(b -> -b.rect.width() * b.rect.depth()))
                    .ifPresent(b -> b.kind = Kind.GREENHOUSE);
        }
        // Loot only where the story put someone's things: the depot, the clinic, the archive, a home and the workshop,
        // with the records chest in the hall (DomeCityCivic) six in all. A chest in every other building made the
        // dome a loot run instead of a place.
        for (Building building : plan.buildings) {
            building.loot = building.role != null && building.kind != Kind.YARD;
        }
    }

    /**
     * The building found, or where the districts rolled none of that kind, the quarter's building nearest the spot
     * turned into one, so the story's places are in every dome.
     */
    private static Building orConverted(Plan plan, Building found, Quarter quarter, Kind kind, double p, double q) {
        if (found != null) {
            return found;
        }
        Building best = null;
        double bestDistance = Double.MAX_VALUE;
        for (Building building : plan.buildings) {
            if (building.quarter != quarter || building.role != null || building.kind == Kind.YARD || building.kind == Kind.GREENHOUSE) {
                continue;
            }
            int[] c = building.centre();
            double distance = Math.hypot(c[0] - p, c[1] - q);
            if (distance < bestDistance) {
                bestDistance = distance;
                best = building;
            }
        }
        if (best != null) {
            best.kind = kind;
        }
        return best;
    }

    private static Building nearest(Plan plan, Kind kind, double p, double q) {
        Building best = null;
        double bestDistance = Double.MAX_VALUE;
        for (Building building : plan.buildings) {
            if (building.kind != kind || building.role != null) {
                continue;
            }
            int[] c = building.centre();
            double distance = Math.hypot(c[0] - p, c[1] - q);
            if (distance < bestDistance) {
                bestDistance = distance;
                best = building;
            }
        }
        return best;
    }
}
