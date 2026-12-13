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
 * Lost means no launched ship that is loaded with dry standing room by her helm, or, before the first launch, no helm
 * left in the start's box.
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
    private static final int[] DISTANCES = {60, 90, 130, 180};
    private static final int[] LATERAL = {0, 45, -45, 90, -90};
    private static final ResourceLocation BUILD = ResourceLocation.fromNamespaceAndPath("packpack", "build_start_now");
    private static final String[] READY = {"thruster", "battery", "screw"};

    /** Set only by the e2e harness's probe, whose terminal has no player near it to have loaded the chunks round the dome. */
    static volatile boolean loadChunksForTest;

    private Keel() {
    }

    /** Whether the player's sub is gone or cannot be boarded, so that a kit may be sold. */
    static boolean lost(ServerLevel level) {
        if (StartStorage.read(level.getServer()).isEmpty()) {
            return false;
        }
        if (level.getServer().getCommandStorage().get(StartStorage.ID).contains(LaunchedSub.KEY, Tag.TAG_COMPOUND)) {
            return LaunchedSub.locate(level).map(sub -> !sub.live() || !LostSub.hasCabin(level)).orElse(false);
        }
        Start start = StartStorage.current(level.getServer());
        BlockPos origin = StartStorage.origin(level);
        Start.IntBox box = start.launchBox().offset(origin);
        for (BlockPos pos : BlockPos.betweenClosed(box.min(), box.max())) {
            if (level.getBlockState(pos).is(RelicHelm.BLOCK.get())) {
                return false;
            }
        }
        return true;
    }

    /** Where the new sub's build origin would go for a terminal at {@code terminal}: the first clear flat site out from its dome. */
    static Optional<BlockPos> site(ServerLevel level, BlockPos terminal) {
        Direction out = outOf(level, terminal);
        Direction across = out.getClockWise();
        for (int distance : DISTANCES) {
            for (int lateral : LATERAL) {
                int x = terminal.getX() + out.getStepX() * distance + across.getStepX() * lateral;
                int z = terminal.getZ() + out.getStepZ() * distance + across.getStepZ() * lateral;
                Optional<BlockPos> origin = originAt(level, x, z);
                if (origin.isPresent()) {
                    return origin;
                }
            }
        }
        return Optional.empty();
    }

    /** The terminal looks into the tube, which runs out to the door at its side: out is a quarter turn from the way it faces. */
    private static Direction outOf(ServerLevel level, BlockPos terminal) {
        BlockState state = level.getBlockState(terminal);
        Direction facing = state.hasProperty(net.minecraft.world.level.block.HorizontalDirectionalBlock.FACING)
                ? state.getValue(net.minecraft.world.level.block.HorizontalDirectionalBlock.FACING) : Direction.NORTH;
        return facing.getOpposite().getCounterClockWise();
    }

    /** The origin for a build centred here if its whole crash site is loaded, flat, clear of domes and vents, and has sea above it. */
    private static Optional<BlockPos> originAt(ServerLevel level, int x, int z) {
        for (int cx = (x + AREA_MIN_X) >> 4; cx <= (x + AREA_MAX_X) >> 4; cx++) {
            for (int cz = (z - AREA_Z) >> 4; cz <= (z + AREA_Z) >> 4; cz++) {
                if (loadChunksForTest) {
                    level.getChunk(cx, cz);
                }
                if (level.getChunkSource().getChunkNow(cx, cz) == null || DomeClearance.reaches(new ChunkPos(cx, cz))) {
                    return Optional.empty();
                }
            }
        }
        if (VentLayout.crowds(x, z) || VentLayout.crowds(x + AREA_MIN_X, z) || VentLayout.crowds(x + AREA_MAX_X, z)) {
            return Optional.empty();
        }
        int low = Integer.MAX_VALUE;
        int high = Integer.MIN_VALUE;
        for (int dx = AREA_MIN_X; dx <= AREA_MAX_X; dx += GRID) {
            for (int dz = -AREA_Z; dz <= AREA_Z; dz += GRID) {
                int floor = level.getHeight(Heightmap.Types.OCEAN_FLOOR, x + dx, z + dz);
                low = Math.min(low, floor);
                high = Math.max(high, floor);
            }
        }
        if (high - low > FLAT) {
            return Optional.empty();
        }
        int floor = high;
        BlockPos origin = new BlockPos(x, floor - SINK, z);
        BlockPos.MutableBlockPos cell = new BlockPos.MutableBlockPos();
        for (int dx = HULL_MIN_X; dx <= HULL_MAX_X; dx++) {
            for (int dz = -HULL_Z; dz <= HULL_Z; dz++) {
                for (int y = floor; y <= origin.getY() + HULL_HEIGHT; y++) {
                    BlockState state = level.getBlockState(cell.set(x + dx, y, z + dz));
                    if (!state.getFluidState().is(net.minecraft.tags.FluidTags.WATER) && state.blocksMotion()) {
                        return Optional.empty();
                    }
                }
            }
        }
        return Optional.of(origin);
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
        boolean built = StartStorage.origin(level).equals(spawn)
                && !server.getCommandStorage().get(StartStorage.ID).contains(LaunchedSub.KEY);
        LOGGER.info("A keel was laid at {}: {}", origin, built ? "the start storage follows it" : "the storage did not take it");
        return built;
    }
}
