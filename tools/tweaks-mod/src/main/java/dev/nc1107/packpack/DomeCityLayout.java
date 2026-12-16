package dev.nc1107.packpack;

import dev.nc1107.packpack.DomeCity.Dir;
import dev.nc1107.packpack.DomeCity.Ground;
import dev.nc1107.packpack.DomeCity.Plan;
import dev.nc1107.packpack.DomeCity.Quarter;
import dev.nc1107.packpack.DomeCity.Rect;
import dev.nc1107.packpack.DomeCityBuildings.Building;
import dev.nc1107.packpack.DomeCityBuildings.Kind;
import java.util.ArrayList;
import java.util.List;
import java.util.SplittableRandom;

/**
 * Where the streets, the quarters and the buildings of the first dome's city go (see {@link DomeCity}).
 * <p>
 * The street plan: Council Way runs straight in from the airlock to the plaza, ending at the spire, which stands on
 * its line beside the council hall. A road rings the plaza, and a square ring road part way out ties the quarters
 * together. The other three ways out of the plaza follow the tube lines Lost Cities builds to the next domes, so a
 * tube always opens onto a street. Buildings line the two rings, facing in: the civic row round the plaza is the
 * tallest, the outer quarters drop to one storey near the glass.
 */
final class DomeCityLayout {

    static final int ROAD_HALF = 2;
    static final int WALK = 2;
    /** Blocks either side of a tube line that stay street, the tube's own width. */
    static final int TUBE_HALF = 7;
    static final int RING_WIDTH = 4;

    private DomeCityLayout() {
    }

    static void lay(Plan plan) {
        int r = (int) Math.floor(plan.radius);
        Rect plaza = plan.plaza;
        int ring = (int) Math.round(plan.radius * 0.58);

        // The ring road round the plaza, then the plaza over it.
        plan.grounds.add(new Ground(plaza.grow(RING_WIDTH + WALK), "walk"));
        plan.grounds.add(new Ground(plaza.grow(RING_WIDTH), "road"));
        plan.grounds.add(new Ground(plaza, "plaza"));

        // The square ring road.
        int outer = ring + ROAD_HALF + WALK;
        for (int sign : new int[]{-1, 1}) {
            plan.grounds.add(new Ground(Rect.of(sign * (ring - ROAD_HALF - WALK), sign * outer, -outer, outer), "walk"));
            plan.grounds.add(new Ground(Rect.of(-outer, outer, sign * (ring - ROAD_HALF - WALK), sign * outer), "walk"));
        }
        for (int sign : new int[]{-1, 1}) {
            plan.grounds.add(new Ground(Rect.of(sign * (ring - ROAD_HALF), sign * (ring + ROAD_HALF), -ring - ROAD_HALF, ring + ROAD_HALF), "road"));
            plan.grounds.add(new Ground(Rect.of(-ring - ROAD_HALF, ring + ROAD_HALF, sign * (ring - ROAD_HALF), sign * (ring + ROAD_HALF)), "road"));
        }

        // Council Way, from the plaza out through the airlock's mouth to the glass.
        Rect way = Rect.of(plaza.p1() + 1, r, plan.doorQ - ROAD_HALF - WALK, plan.doorQ + ROAD_HALF + WALK);
        plan.grounds.add(new Ground(way, "walk"));
        plan.grounds.add(new Ground(Rect.of(plaza.p1() + 1, r, plan.doorQ - ROAD_HALF, plan.doorQ + ROAD_HALF), "way"));
        // Along the tube lines: inwards on the far side, and both ways across.
        Rect far = Rect.of(-r, plaza.p0() - 1, plan.tubeQ - TUBE_HALF, plan.tubeQ + TUBE_HALF);
        Rect across = Rect.of(plan.tubeP - TUBE_HALF, plan.tubeP + TUBE_HALF, plaza.q1() + 1, r);
        Rect back = Rect.of(plan.tubeP - TUBE_HALF, plan.tubeP + TUBE_HALF, -r, plaza.q0() - 1);
        for (Rect avenue : List.of(far, across, back)) {
            plan.grounds.add(new Ground(avenue, "verge"));
        }
        plan.grounds.add(new Ground(Rect.of(-r, plaza.p0() - 1, plan.tubeQ - ROAD_HALF - WALK, plan.tubeQ + ROAD_HALF + WALK), "walk"));
        plan.grounds.add(new Ground(Rect.of(-r, plaza.p0() - 1, plan.tubeQ - ROAD_HALF, plan.tubeQ + ROAD_HALF), "road"));
        for (Rect avenue : List.of(across, back)) {
            plan.grounds.add(new Ground(Rect.of(plan.tubeP - ROAD_HALF - WALK, plan.tubeP + ROAD_HALF + WALK, avenue.q0(), avenue.q1()), "walk"));
            plan.grounds.add(new Ground(Rect.of(plan.tubeP - ROAD_HALF, plan.tubeP + ROAD_HALF, avenue.q0(), avenue.q1()), "road"));
        }
        // The forecourt in front of the airlock: the first thing a player stands on.
        plan.grounds.add(new Ground(Rect.of(plan.mouthP() - 6, r, plan.doorQ - 6, plan.doorQ + 6), "forecourt"));
        plan.landmarks.put("airlock_mouth", new int[]{plan.mouthP(), plan.doorQ});

        List<Rect> keepClear = new ArrayList<>(List.of(way.grow(1), far, across, back, plaza.grow(RING_WIDTH + WALK),
                Rect.of(plan.mouthP() - 7, r, plan.doorQ - 7, plan.doorQ + 7)));
        for (int sign : new int[]{-1, 1}) {
            keepClear.add(Rect.of(sign * (ring - ROAD_HALF - WALK), sign * outer, -outer, outer));
            keepClear.add(Rect.of(-outer, outer, sign * (ring - ROAD_HALF - WALK), sign * outer));
        }

        civicCentre(plan);
        int inner = plaza.p1() + RING_WIDTH + WALK + 1;
        int innerQ = plaza.q1() + RING_WIDTH + WALK + 1;
        int innerQLow = plaza.q0() - RING_WIDTH - WALK - 1;
        int innerP0 = plaza.p0() - RING_WIDTH - WALK - 1;
        int ringIn = ring - ROAD_HALF - WALK - 1;
        int ringOut = outer + 1;
        // The civic row: between the plaza's ring road and the square ring, facing the plaza.
        row(plan, keepClear, Rect.of(inner, ringIn, -ringIn, ringIn), Dir.IN, true);
        row(plan, keepClear, Rect.of(innerP0, -ringIn, -ringIn, ringIn), Dir.OUT, true);
        row(plan, keepClear, Rect.of(innerP0 + 1, inner - 1, innerQ, ringIn), Dir.BACK, true);
        row(plan, keepClear, Rect.of(innerP0 + 1, inner - 1, innerQLow, -ringIn), Dir.SIDE, true);
        // The outer quarters: from the square ring out to the glass, facing the ring.
        row(plan, keepClear, Rect.of(ringOut, r, -outer, outer), Dir.IN, false);
        row(plan, keepClear, Rect.of(-ringOut, -r, -outer, outer), Dir.OUT, false);
        row(plan, keepClear, Rect.of(-ringOut + 1, ringOut - 1, ringOut, r), Dir.BACK, false);
        row(plan, keepClear, Rect.of(-ringOut + 1, ringOut - 1, -ringOut, -r), Dir.SIDE, false);

        storyPlaces(plan);
        DomeCityProps.lay(plan);
    }

    /** The hall in the middle, the spire on Council Way's line, the walk between them and the dry fountain. */
    private static void civicCentre(Plan plan) {
        plan.pieces.add(new DomeCityCivic.Hall(plan));
        plan.pieces.add(new DomeCityCivic.Spire(plan));
        plan.landmarks.put("council_hall", new int[]{0, 0});
        plan.landmarks.put("council_records", new int[]{DomeCityCivic.Hall.HALF - 1, 0});
        plan.landmarks.put("spire", new int[]{0, plan.doorQ});
    }

    /**
     * Fills a band with buildings fronting one way, left to right along it, skipping the streets that cross it. A
     * building is as deep as the band (up to 11) where the glass allows, shallower where it curves in, and left out
     * when not even one storey fits under the glass: that ground stays a garden.
     */
    private static void row(Plan plan, List<Rect> keepClear, Rect band, Dir front, boolean civic) {
        boolean alongQ = front == Dir.IN || front == Dir.OUT;
        int from = alongQ ? band.q0() : band.p0();
        int to = alongQ ? band.q1() : band.p1();
        int depthFrom = alongQ ? (front == Dir.IN ? band.p0() : band.p1()) : (front == Dir.BACK ? band.q0() : band.q1());
        int depthStep = front == Dir.IN || front == Dir.BACK ? 1 : -1;
        int bandDepth = alongQ ? band.width() : band.depth();
        SplittableRandom random = plan.random(band.p0() * 31L + band.q0() * 17L + front.ordinal());
        int at = from + 1;
        while (at <= to) {
            int width = 7 + random.nextInt(civic ? 7 : 6);
            Building placed = null;
            for (int depth = Math.min(11, bandDepth - 1); depth >= 5 && placed == null; depth -= 2) {
                for (int w = width; w >= 6 && placed == null; w -= 2) {
                    int a0 = depthFrom + depthStep;
                    int a1 = depthFrom + depthStep * depth;
                    Rect rect = alongQ ? Rect.of(a0, a1, at, at + w - 1) : Rect.of(at, at + w - 1, a0, a1);
                    if ((alongQ ? rect.q1() : rect.p1()) > to) {
                        continue;
                    }
                    placed = fit(plan, keepClear, rect, front, civic, random);
                }
            }
            if (placed == null) {
                at += 2;
                continue;
            }
            plan.buildings.add(placed);
            plan.pieces.add(placed);
            keepClear.add(placed.rect);
            at = (alongQ ? placed.rect.q1() : placed.rect.p1()) + 2 + random.nextInt(2);
        }
    }

    private static Building fit(Plan plan, List<Rect> keepClear, Rect rect, Dir front, boolean civic, SplittableRandom random) {
        for (Rect clear : keepClear) {
            if (clear.overlaps(rect, 0)) {
                return null;
            }
        }
        if (rect.reach() > plan.radius - 4) {
            return null;
        }
        double reach = rect.reach();
        int roomUnder = plan.ceilingAt(reach) - plan.street - 2;
        int fits = roomUnder / DomeCity.STOREY;
        int wanted;
        if (civic) {
            wanted = reach < plan.radius * 0.45 ? 4 : 3;
        } else {
            wanted = reach < plan.radius * 0.72 ? 3 : reach < plan.radius * 0.84 ? 2 : 1;
        }
        wanted -= random.nextInt(2);
        int floors = Math.max(1, Math.min(wanted, fits));
        if (fits < 1) {
            return null;
        }
        Quarter quarter = civic ? Quarter.CIVIC : quarterOf(plan, rect);
        Kind kind = kindFor(quarter, floors, random);
        return new Building(plan, rect, front, floors, quarter, kind, random.nextLong());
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
        Building depot = nearest(plan, Kind.DEPOT, plan.mouthP(), plan.doorQ);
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
        Building workshop = nearest(plan, Kind.WORKSHOP, -plan.radius, -plan.radius);
        if (workshop != null) {
            workshop.role = "workshop";
            plan.landmarks.put("workshop", workshop.centre());
        }
        Building yard = null;
        for (DomeCity.Quarter quarter : List.of(Quarter.WORKS, Quarter.GARDENS, Quarter.HOMES)) {
            for (Building building : plan.buildings) {
                if (building.quarter == quarter && building.role == null
                        && building.rect.width() >= 6 && building.rect.depth() >= 6
                        && (yard == null || building.rect.width() * building.rect.depth() > yard.rect.width() * yard.rect.depth())) {
                    yard = building;
                }
            }
            if (yard != null) {
                break;
            }
        }
        if (yard != null) {
            yard.kind = Kind.YARD;
            yard.role = "yard";
            plan.landmarks.put("works_yard", yard.centre());
        }
        int loot = 0;
        for (Building building : plan.buildings) {
            if (building.role != null && building.kind != Kind.YARD) {
                building.loot = true;
                loot++;
            }
        }
        // A few more chests in ordinary homes and offices, so a player who looks around is paid for it.
        SplittableRandom random = plan.random(77);
        for (Building building : plan.buildings) {
            if (loot >= 8) {
                break;
            }
            if (!building.loot && (building.kind == Kind.HOME || building.kind == Kind.OFFICE || building.kind == Kind.DEPOT)
                    && random.nextInt(4) == 0) {
                building.loot = true;
                loot++;
            }
        }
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
