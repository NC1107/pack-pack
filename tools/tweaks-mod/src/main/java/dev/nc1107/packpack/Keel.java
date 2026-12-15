package dev.nc1107.packpack;

import com.mojang.logging.LogUtils;
import java.util.Optional;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.nbt.Tag;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.level.ChunkPos;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.levelgen.Heightmap;
import net.minecraft.world.phys.Vec3;
import org.slf4j.Logger;

/**
 * The relic keel kit: a new start sub for a player whose own is lost, built by the world datapack's own start build
 * ({@code build_start_now}) at a clear stretch of sea floor outside the dome whose terminal sold it, then made
 * launch-ready (thruster seated, battery repaired, screw mounted) like the test command does. Laying it writes the
 * new sub's place into the start storage the way the first build did and forgets the launched ship, so the respawn,
 * the wake spot, the helm's launch and the dock all follow the new sub and the old one is only a ship in the sea.
 * <p>
 * Lost means a launched ship that is destroyed or has no dry standing room by her helm, or, before the first launch,
 * no helm left in the start's box. A ship that is only unloaded is not lost ({@link KeelWatch}).
 */
final class Keel {
    private static final Logger LOGGER = LogUtils.getLogger();
    /** How far under the sea floor's first water block the build's origin lies (start_sub.CRASH_SINK; a test checks it). */
    static final int SINK = 2;
    /** How far over the build's origin the start's spawn cell stands, which the storage's x, y and z name (start_sub.SPAWN_REL; a test checks it). */
    static final int SPAWN_ABOVE = 4;
    /** The build's crash site and the sub's own box, in blocks from the origin (start_sub.build_area and launch_box). */
    static final int AREA_MIN_X = -47;
    static final int AREA_MAX_X = 29;
    static final int AREA_Z = 19;
    static final int HULL_MIN_X = -12;
    static final int HULL_MAX_X = 14;
    static final int HULL_Z = 11;
    static final int HULL_HEIGHT = 15;
    /** The most the floor may rise and fall across the crash site: the crater the build digs and the mounds it piles assume a flat one. */
    static final int FLAT = 1;
    static final int GRID = 4;
    /** How far past the dome's basin the candidate sites lie along the way out from its door, and how far to each side. */
    private static final int[] OUTWARD = {30, 90, 180, 300};
    private static final int[] LATERAL = {0, 60, -60, 120, -120, 180, -180};
    /** The relief the generator may promise for a site to be loaded and looked at, its sampling grid, and how many sites are loaded at most. */
    private static final int ROUGH_RELIEF = 4;
    /** The first water block over the plain the start sub stands on (world_layers.START_FLOOR_Y; a test checks it), and how far a site's floor may be from it. */
    static final int START_FLOOR_Y = -13;
    private static final int FLOOR_TOLERANCE = 3;
    private static final int NO_FLOOR = Integer.MIN_VALUE;
    private static final int ROUGH_GRID = 8;
    private static final int MAX_LOADED = 6;
    private static final java.util.Map<BlockPos, Optional<BlockPos>> remembered = new java.util.concurrent.ConcurrentHashMap<>();
    private static final ResourceLocation BUILD = ResourceLocation.fromNamespaceAndPath("packpack", "build_start_now");
    private static final String[] READY = {"thruster", "battery", "screw"};

    private Keel() {
    }

    /** What is known of the player's sub: whole, lost for good, or not yet found out. */
    enum Standing { INTACT, LOST, UNKNOWN }

    /**
     * Whether the player's sub is gone or cannot be boarded, so that a kit may be sold. A launched sub that is not
     * loaded is only unloaded until a search of her last place says otherwise, and a kit is never sold on unknown.
     */
    static Standing standing(ServerLevel level) {
        if (StartStorage.read(level.getServer()).isEmpty()) {
            return Standing.INTACT;
        }
        if (level.getServer().getCommandStorage().get(StartStorage.ID).contains(LaunchedSub.KEY, Tag.TAG_COMPOUND)) {
            return LaunchedSub.locate(level).map(sub -> sub.live()
                    ? (LostSub.hasCabin(level) ? Standing.INTACT : Standing.LOST)
                    : KeelWatch.ask(level, sub)).orElse(Standing.INTACT);
        }
        Start start = StartStorage.current(level.getServer());
        BlockPos origin = StartStorage.origin(level);
        Start.IntBox box = start.launchBox().offset(origin);
        for (BlockPos pos : BlockPos.betweenClosed(box.min(), box.max())) {
            if (level.getBlockState(pos).is(RelicHelm.BLOCK.get())) {
                return Standing.INTACT;
            }
        }
        return Standing.LOST;
    }

    static boolean lost(ServerLevel level) {
        return standing(level) == Standing.LOST;
    }

    /**
     * Where the new sub's build origin would go for a terminal at {@code terminal}: the first clear flat site out from
     * the dome whose terminal it is, past the basin the dome sits in. Candidates are ranked by how flat the generator
     * says their floor will be, which loads nothing, and only the flattest few are loaded and judged by their real blocks.
     */
    static Optional<BlockPos> site(ServerLevel level, BlockPos terminal) {
        return search(level, terminal, null);
    }

    /** Every candidate site with the reason it was turned down, for the e2e harness's survey. */
    static java.util.List<String> survey(ServerLevel level, BlockPos terminal) {
        java.util.List<String> lines = new java.util.ArrayList<>();
        search(level, terminal, lines);
        return lines;
    }

    private record Candidate(int x, int z, int relief) {
    }

    /** What the generator says about the floor across a site: how far it rises and falls, and its highest block. */
    private record Floor(int relief, int top) {
    }

    private static Optional<BlockPos> search(ServerLevel level, BlockPos terminal, @org.jetbrains.annotations.Nullable java.util.List<String> report) {
        Optional<BlockPos> known = remembered.getOrDefault(terminal, Optional.empty());
        if (known.isPresent() && report == null && fits(level, known.get())) {
            return known;
        }
        Optional<FirstAirlock.Dome> dome = FirstAirlock.locateDome(level, terminal.getX(), terminal.getZ());
        if (dome.isEmpty()) {
            return Optional.empty();
        }
        Direction out = CouncilSite.out(dome.get().centre(), dome.get().door());
        Direction across = out.getClockWise();
        java.util.List<Candidate> candidates = new java.util.ArrayList<>();
        for (int reach : OUTWARD) {
            for (int lateral : LATERAL) {
                int x = dome.get().centre().getX() + out.getStepX() * (WorldLayers.DOME_CLEARANCE + reach) + across.getStepX() * lateral;
                int z = dome.get().centre().getZ() + out.getStepZ() * (WorldLayers.DOME_CLEARANCE + reach) + across.getStepZ() * lateral;
                String refusal = outOfTheWay(x, z);
                if (refusal != null) {
                    note(report, x, z, refusal);
                    continue;
                }
                Floor floor = floorAhead(level, x, z);
                if (Math.abs(floor.top() - START_FLOOR_Y) > FLOOR_TOLERANCE) {
                    note(report, x, z, "floor at " + floor.top() + ", not on the plain the start stands on");
                    continue;
                }
                if (floor.relief() > ROUGH_RELIEF) {
                    note(report, x, z, "generator relief " + floor.relief());
                    continue;
                }
                candidates.add(new Candidate(x, z, floor.relief()));
            }
        }
        candidates.sort(java.util.Comparator.comparingInt(Candidate::relief));
        for (Candidate candidate : candidates.subList(0, Math.min(MAX_LOADED, candidates.size()))) {
            StringBuilder why = new StringBuilder();
            Optional<BlockPos> origin = originAt(level, candidate.x(), candidate.z(), why);
            note(report, candidate.x(), candidate.z(), origin.isPresent() ? "clear (generator relief " + candidate.relief() + ")" : why.toString());
            if (origin.isPresent()) {
                remembered.put(terminal, origin);
                return origin;
            }
        }
        return Optional.empty();
    }

    private static void note(@org.jetbrains.annotations.Nullable java.util.List<String> report, int x, int z, String what) {
        if (report != null) {
            report.add(x + "," + z + ": " + what);
        }
    }

    /** Why a place is out for good (a dome's basin or a vent field is in the way), or null. Loads nothing. */
    @org.jetbrains.annotations.Nullable
    private static String outOfTheWay(int x, int z) {
        for (int cx = (x + AREA_MIN_X) >> 4; cx <= (x + AREA_MAX_X) >> 4; cx++) {
            for (int cz = (z - AREA_Z) >> 4; cz <= (z + AREA_Z) >> 4; cz++) {
                if (DomeClearance.reaches(new ChunkPos(cx, cz))) {
                    return "chunk " + cx + "," + cz + " near a dome";
                }
            }
        }
        return VentLayout.crowds(x, z) || VentLayout.crowds(x + AREA_MIN_X, z) || VentLayout.crowds(x + AREA_MAX_X, z) ? "vents crowd it" : null;
    }

    /**
     * The first water block over the sea floor in a column, found by looking at the blocks round the plain's level: the
     * chunk's own height map was seen to say the sea's surface for columns whose blocks were solid sand a sea deep down.
     */
    private static int floorAt(ServerLevel level, int x, int z) {
        BlockPos.MutableBlockPos cell = new BlockPos.MutableBlockPos();
        for (int y = START_FLOOR_Y + FLOOR_TOLERANCE; y >= START_FLOOR_Y - FLOOR_TOLERANCE; y--) {
            if (level.getBlockState(cell.set(x, y, z)).blocksMotion()) {
                return y + 1;
            }
        }
        return NO_FLOOR;
    }

    /** How much the floor rises and falls across the crash site according to the chunk generator, without making a chunk. */
    private static Floor floorAhead(ServerLevel level, int x, int z) {
        var generator = level.getChunkSource().getGenerator();
        var random = level.getChunkSource().randomState();
        int low = Integer.MAX_VALUE;
        int high = Integer.MIN_VALUE;
        for (int dx = AREA_MIN_X; dx <= AREA_MAX_X; dx += ROUGH_GRID) {
            for (int dz = -AREA_Z; dz <= AREA_Z; dz += ROUGH_GRID) {
                int floor = generator.getBaseHeight(x + dx, z + dz, Heightmap.Types.OCEAN_FLOOR_WG, level, random);
                low = Math.min(low, floor);
                high = Math.max(high, floor);
            }
        }
        return new Floor(high - low, high);
    }

    /** Whether a site found before still has what the build needs, judged on the chunks that are loaded now. */
    private static boolean fits(ServerLevel level, BlockPos origin) {
        return originAt(level, origin.getX(), origin.getZ(), new StringBuilder()).map(origin::equals).orElse(false);
    }

    /** The terminal looks into the tube, which runs out to the door at its side: out is a quarter turn from the way it faces. */
    private static Direction outOf(ServerLevel level, BlockPos terminal) {
        BlockState state = level.getBlockState(terminal);
        Direction facing = state.hasProperty(net.minecraft.world.level.block.HorizontalDirectionalBlock.FACING)
                ? state.getValue(net.minecraft.world.level.block.HorizontalDirectionalBlock.FACING) : Direction.NORTH;
        return facing.getOpposite().getCounterClockWise();
    }

    /** The origin for a build centred here if its whole crash site is flat, clear of solid blocks above the floor, and has sea above it. Loads its chunks. */
    private static Optional<BlockPos> originAt(ServerLevel level, int x, int z, StringBuilder why) {
        for (int cx = (x + AREA_MIN_X) >> 4; cx <= (x + AREA_MAX_X) >> 4; cx++) {
            for (int cz = (z - AREA_Z) >> 4; cz <= (z + AREA_Z) >> 4; cz++) {
                level.getChunk(cx, cz);
            }
        }
        int low = Integer.MAX_VALUE;
        int high = Integer.MIN_VALUE;
        for (int dx = AREA_MIN_X; dx <= AREA_MAX_X; dx += GRID) {
            for (int dz = -AREA_Z; dz <= AREA_Z; dz += GRID) {
                int floor = floorAt(level, x + dx, z + dz);
                if (floor == NO_FLOOR) {
                    return refuse(why, "no sea floor within reach of the plain at " + (x + dx) + "," + (z + dz));
                }
                low = Math.min(low, floor);
                high = Math.max(high, floor);
            }
        }
        if (high - low > FLAT) {
            return refuse(why, "floor relief " + (high - low) + " (" + low + ".." + high + ")");
        }
        int floor = high;
        BlockPos origin = new BlockPos(x, floor - SINK, z);
        BlockPos.MutableBlockPos cell = new BlockPos.MutableBlockPos();
        for (int dx = HULL_MIN_X; dx <= HULL_MAX_X; dx++) {
            for (int dz = -HULL_Z; dz <= HULL_Z; dz++) {
                for (int y = floor; y <= origin.getY() + HULL_HEIGHT; y++) {
                    BlockState state = level.getBlockState(cell.set(x + dx, y, z + dz));
                    if (!state.getFluidState().is(net.minecraft.tags.FluidTags.WATER) && state.blocksMotion()) {
                        return refuse(why, "solid " + state.getBlock() + " in the hull's box");
                    }
                }
            }
        }
        return Optional.of(origin);
    }

    private static Optional<BlockPos> refuse(StringBuilder why, String reason) {
        why.append(reason);
        return Optional.empty();
    }

    /**
     * Builds the sub at {@code origin} and makes her ready. The crash site's chunks are loaded first (the build fills
     * across them), and the function runs positioned at the origin because every command in it is relative.
     */
    static boolean lay(ServerLevel level, BlockPos origin) {
        var server = level.getServer();
        for (int cx = (origin.getX() + AREA_MIN_X) >> 4; cx <= (origin.getX() + AREA_MAX_X) >> 4; cx++) {
            for (int cz = (origin.getZ() - AREA_Z) >> 4; cz <= (origin.getZ() + AREA_Z) >> 4; cz++) {
                level.getChunk(cx, cz);
            }
        }
        var build = server.getFunctions().get(BUILD);
        if (build.isEmpty()) {
            LOGGER.error("The datapack has no {}: no keel can be laid", BUILD);
            return false;
        }
        var at = server.createCommandSourceStack().withLevel(level).withPosition(Vec3.atLowerCornerOf(origin))
                .withSuppressedOutput().withPermission(4);
        server.getFunctions().execute(build.get(), at);
        BlockPos spawn = origin.above(SPAWN_ABOVE);
        var readyAt = at.withPosition(Vec3.atLowerCornerOf(spawn));
        for (String part : READY) {
            server.getFunctions().get(ResourceLocation.fromNamespaceAndPath("packpack", "sub_ready_" + part))
                    .ifPresent(function -> server.getFunctions().execute(function, readyAt));
        }
        LOGGER.info("A keel was laid at {}", origin);
        return true;
    }
}
