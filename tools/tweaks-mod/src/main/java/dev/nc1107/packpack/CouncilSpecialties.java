package dev.nc1107.packpack;

import java.util.ArrayList;
import java.util.Comparator;
import java.util.List;
import net.minecraft.core.BlockPos;

/**
 * What each dome is known for, so the domes are not the same dome: a name, one of {@link #ALL} five specialties, a few
 * wares only that kind of dome sells ({@link Specialty#wares}) and one request only it posts, which pays more than
 * the same effort would anywhere ({@link Specialty#wanted}). The domes stand on a grid, and a dome's place in it is all
 * its name and specialty come from, so they need no saved data and a restart gives the same ones.
 * <p>
 * The specialties are dealt out along a lattice, cell x plus twice cell z, so the four domes next to a dome by an axis
 * of the grid have four other specialties, and every one of the eight round it differs from it. A dome's board is
 * the core one of {@link CouncilRules} plus its specialty, so the first dome keeps everything the quests name.
 * <p>
 * No ware here is asked for by any request of any dome and no request here is sold by any ware, so a ware bought at one
 * dome can never be handed in at another for more than it cost.
 */
final class CouncilSpecialties {
    static final long SALT = 0x5bec1a17e5L;

    /** What the sea's domes are named from: a place word and a kind of place. */
    private static final List<String> PLACES = List.of("Tern", "Kelp", "Cinder", "Brine", "Gannet", "Skerry", "Lantern", "Marrow",
            "Drift", "Pale", "Ember", "Halyard", "Sable", "Wren", "Thistle", "Anchor");
    private static final List<String> KINDS = List.of("Reach", "Shoal", "Deep", "Haven", "Rest", "Mooring", "Landing", "Cross",
            "Hollow", "Watch", "Quay", "Narrows");

    /** Dome cells are at least this far from the world's origin or they have no dome: Lost Cities keeps the spawn clear. */
    private static final double FREE = WorldLayers.DOME_FREE_RADIUS;

    /** A specialty's ware keys start with its own key, so no allowance at one kind of dome counts against another's. */
    record Specialty(String key, String name, String sells, List<CouncilRules.Ware> wares, CouncilRules.Request wanted) {
    }

    private static CouncilRules.Ware ware(String specialty, String key, String item, int count, int price, int limit) {
        return new CouncilRules.Ware(specialty + "_" + key, item, count, price, limit, CouncilRules.Kind.PLAIN);
    }

    static final List<Specialty> ALL = List.of(
            new Specialty("fishery", "Fishery", "worms, bait and fishing journals", List.of(
                    ware("fishery", "worm", "aquaculture:worm", 16, 2, 4),
                    ware("fishery", "bait", "tide:bait", 8, 3, 4),
                    ware("fishery", "journal", "tide:fishing_journal", 1, 8, 1)),
                    new CouncilRules.Request("oceansdelight:kelp_encrusted_cod", 4, 4)),
            new Specialty("greenhouse", "Greenhouse", "rich soil, onions and more seed", List.of(
                    ware("greenhouse", "beetroot", "minecraft:beetroot_seeds", 8, 1, 4),
                    ware("greenhouse", "melon", "minecraft:melon_seeds", 4, 2, 4),
                    ware("greenhouse", "pumpkin", "minecraft:pumpkin_seeds", 4, 2, 4),
                    ware("greenhouse", "onion", "farmersdelight:onion", 4, 2, 4),
                    ware("greenhouse", "soil", "farmersdelight:rich_soil", 4, 3, 4)),
                    new CouncilRules.Request("farmersdelight:ratatouille", 4, 4)),
            new Specialty("reef", "Reef", "living coral, sea pickles and prismarine crystals", List.of(
                    ware("reef", "brain", "minecraft:brain_coral", 2, 3, 4),
                    ware("reef", "fire", "minecraft:fire_coral", 2, 3, 4),
                    ware("reef", "pickle", "minecraft:sea_pickle", 4, 1, 4),
                    ware("reef", "crystals", "minecraft:prismarine_crystals", 4, 4, 4)),
                    new CouncilRules.Request("minecraft:ink_sac", 16, 5)),
            new Specialty("workshop", "Workshop", "shafts, cogwheels and belts", List.of(
                    ware("workshop", "shaft", "create:shaft", 8, 2, 4),
                    ware("workshop", "cogwheel", "create:cogwheel", 4, 2, 4),
                    ware("workshop", "belt", "create:belt_connector", 2, 3, 4)),
                    new CouncilRules.Request("gtceu:bronze_rod", 8, 8)),
            new Specialty("archive", "Archive", "paper, ink, an altimeter and a globe", List.of(
                    ware("archive", "paper", "minecraft:paper", 8, 2, 4),
                    ware("archive", "ink", "supplementaries:antique_ink", 1, 4, 2),
                    ware("archive", "altimeter", "supplementaries:altimeter", 1, 6, 1),
                    ware("archive", "globe", "supplementaries:globe", 1, 10, 1)),
                    new CouncilRules.Request("minecraft:book", 4, 3)));

    /** A dome's place on the grid: which cell of the dome lattice it stands in. */
    record Cell(long x, long z) {
    }

    private CouncilSpecialties() {
    }

    /** The cell of the dome whose terminal is at {@code terminal}: a terminal stands within a hundred blocks of its dome's centre. */
    static Cell cellOf(long terminal) {
        long half = WorldLayers.DOME_GRID / 2;
        return new Cell(Math.floorDiv(BlockPos.getX(terminal) - WorldLayers.DOME_X + half, (long) WorldLayers.DOME_GRID),
                Math.floorDiv(BlockPos.getZ(terminal) - WorldLayers.DOME_Z + half, (long) WorldLayers.DOME_GRID));
    }

    static int centreX(Cell cell) {
        return (int) (WorldLayers.DOME_X + cell.x() * WorldLayers.DOME_GRID);
    }

    static int centreZ(Cell cell) {
        return (int) (WorldLayers.DOME_Z + cell.z() * WorldLayers.DOME_GRID);
    }

    /** Whether the cell has a dome at all: none within the free radius of the origin. */
    static boolean hasDome(Cell cell) {
        return Math.hypot(centreX(cell), centreZ(cell)) >= FREE;
    }

    static Specialty specialtyOf(Cell cell, long salt) {
        List<Integer> order = new ArrayList<>();
        for (int i = 0; i < ALL.size(); i++) {
            order.add(i);
        }
        order.sort(Comparator.comparingLong(i -> CouncilRules.mix(salt ^ (i * 0x9e3779b97f4a7c15L))));
        long shift = Math.floorMod(CouncilRules.mix(salt), (long) ALL.size());
        return ALL.get(order.get((int) Math.floorMod(cell.x() + 2 * cell.z() + shift, (long) ALL.size())));
    }

    /** The place word is dealt along a lattice like the specialty, so no two domes side by side share it. */
    static String nameOf(Cell cell, long salt) {
        long shift = Math.floorMod(CouncilRules.mix(salt + 1), (long) PLACES.size());
        long h = CouncilRules.mix(CouncilRules.mix(cell.x() * 0x9e3779b97f4a7c15L + salt) ^ (cell.z() * 0xc2b2ae3d27d4eb4fL + 1));
        return PLACES.get((int) Math.floorMod(cell.x() + 5 * cell.z() + shift, (long) PLACES.size())) + " " + KINDS.get((int) Math.floorMod(h, (long) KINDS.size()));
    }

    static Specialty at(long terminal) {
        return specialtyOf(cellOf(terminal), SALT);
    }

    static String nameAt(long terminal) {
        return nameOf(cellOf(terminal), SALT);
    }

    /** A dome near another: its name and specialty and the way and how far to it from a terminal. */
    record Neighbour(String name, Specialty specialty, int distance, int bearing) {
    }

    private static final int[][] AROUND = {{0, -1}, {1, 0}, {0, 1}, {-1, 0}};

    /** The domes on the four sides of the one the terminal is in, nearest first, as far as the world has them. */
    static List<Neighbour> neighbours(long terminal) {
        Cell cell = cellOf(terminal);
        double x = BlockPos.getX(terminal);
        double z = BlockPos.getZ(terminal);
        List<Neighbour> found = new ArrayList<>();
        for (int[] step : AROUND) {
            Cell other = new Cell(cell.x() + step[0], cell.z() + step[1]);
            if (hasDome(other)) {
                double dx = centreX(other) - x;
                double dz = centreZ(other) - z;
                found.add(new Neighbour(nameOf(other, SALT), specialtyOf(other, SALT), (int) Math.round(Math.hypot(dx, dz)), Compass.bearing(dx, dz)));
            }
        }
        found.sort(Comparator.comparingInt(Neighbour::distance));
        return found;
    }
}
