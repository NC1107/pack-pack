package dev.nc1107.packpack;

import net.minecraft.core.BlockPos;
import net.minecraft.nbt.CompoundTag;
import net.minecraft.nbt.Tag;

import java.util.ArrayList;
import java.util.List;
import java.util.Optional;

/**
 * Where the start sub's parts are, as written by the worldgen datapack into the command storage
 * packpack:start. Everything is an offset from the start's origin (see {@link StartStorage#origin}, never
 * the shared world spawn, which other mods move). The first dome's airlock is not part of it: it depends on the
 * seed and is worked out by {@link FirstAirlock}. Worlds made before the storage existed have none of it, so {@link #LEGACY} carries
 * the saucer's footprint the mod used to hard-code, and without a cradle, screw or cabin box the
 * launch skips those checks.
 */
public record Start(IntBox launchBox, Optional<IntBox> cabin, Optional<BlockPos> cradle, Optional<BlockPos> screw,
                    BlockPos wake, Optional<BlockPos> door) {

    /** The propellers of the screw: a 3x3 on the transom, in the plane across the ship's length. */
    public static final int SCREW_SIZE = 3;
    public static final int SCREW_BLADES = SCREW_SIZE * SCREW_SIZE;

    /** The saucer's cabin, which the flood check looks for water in: this radius around the spawn, this tall. */
    static final int LEGACY_CABIN_RADIUS = 9;
    static final int LEGACY_CABIN_HEIGHT = 5;

    /** The saucer's footprint around the spawn on its deck, reaching the south airlock and stopping short of
     *  the west, and where a player who lost the sub wakes on the floor behind it. Only worlds without the storage use it. */
    public static final Start LEGACY = new Start(
            new IntBox(-13, -2, -14, 14, 8, 14),
            Optional.empty(), Optional.empty(), Optional.empty(),
            new BlockPos(-16, -1, 0), Optional.empty());

    /** Empty unless the storage holds a launch box, which every version of it has. */
    public static Optional<Start> parse(CompoundTag storage) {
        Optional<IntBox> launch = IntBox.of(storage, "launch_box");
        if (launch.isEmpty()) {
            return Optional.empty();
        }
        return Optional.of(new Start(
                launch.get(),
                IntBox.of(storage, "cabin"),
                point(storage, "cradle"),
                point(storage, "screw"),
                point(storage, "wake").or(() -> point(storage, "pod")).orElse(LEGACY.wake),
                point(storage, "door")));
    }

    /**
     * The spawn cell the offsets are measured from, as the build recorded it in the storage's {@code x},
     * {@code y} and {@code z}. A world built before x and z were stored has only the height, with the build at
     * x 0 z 0, which still beats the shared world spawn because a mod can move that one. Empty when the world
     * has no start storage at all.
     */
    public static Optional<BlockPos> parseOrigin(CompoundTag storage) {
        if (!storage.contains("launch_box", Tag.TAG_INT_ARRAY) || !storage.contains("y", Tag.TAG_ANY_NUMERIC)) {
            return Optional.empty();
        }
        return Optional.of(new BlockPos(storage.getInt("x"), storage.getInt("y"), storage.getInt("z")));
    }

    /** The cells of the screw around its centre. */
    public static List<BlockPos> screwCells(BlockPos centre) {
        List<BlockPos> cells = new ArrayList<>(SCREW_BLADES);
        for (int dy = -1; dy <= 1; dy++) {
            for (int dz = -1; dz <= 1; dz++) {
                cells.add(centre.offset(0, dy, dz));
            }
        }
        return cells;
    }

    private static Optional<BlockPos> point(CompoundTag storage, String key) {
        if (!storage.contains(key, Tag.TAG_INT_ARRAY)) {
            return Optional.empty();
        }
        int[] v = storage.getIntArray(key);
        return v.length == 3 ? Optional.of(new BlockPos(v[0], v[1], v[2])) : Optional.empty();
    }

    /** An axis-aligned block box with inclusive corners. */
    public record IntBox(int minX, int minY, int minZ, int maxX, int maxY, int maxZ) {

        static Optional<IntBox> of(CompoundTag storage, String key) {
            if (!storage.contains(key, Tag.TAG_INT_ARRAY)) {
                return Optional.empty();
            }
            int[] v = storage.getIntArray(key);
            if (v.length != 6) {
                return Optional.empty();
            }
            return Optional.of(new IntBox(Math.min(v[0], v[3]), Math.min(v[1], v[4]), Math.min(v[2], v[5]),
                    Math.max(v[0], v[3]), Math.max(v[1], v[4]), Math.max(v[2], v[5])));
        }

        public IntBox offset(BlockPos by) {
            return new IntBox(minX + by.getX(), minY + by.getY(), minZ + by.getZ(),
                    maxX + by.getX(), maxY + by.getY(), maxZ + by.getZ());
        }

        public boolean contains(BlockPos pos) {
            return pos.getX() >= minX && pos.getX() <= maxX && pos.getY() >= minY && pos.getY() <= maxY
                    && pos.getZ() >= minZ && pos.getZ() <= maxZ;
        }

        public BlockPos min() {
            return new BlockPos(minX, minY, minZ);
        }

        public BlockPos max() {
            return new BlockPos(maxX, maxY, maxZ);
        }
    }
}
