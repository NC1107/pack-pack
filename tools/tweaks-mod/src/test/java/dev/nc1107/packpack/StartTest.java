package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.google.gson.JsonArray;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.util.HashSet;
import java.util.Optional;
import net.minecraft.core.BlockPos;
import net.minecraft.nbt.CompoundTag;
import org.junit.jupiter.api.Test;

class StartTest {

    /** tools/start_sub.py storage(), which build_worldgen writes into packpack:start; tests/test_start_sub.py keeps this copy equal. */
    private static CompoundTag worldgen() throws IOException {
        try (InputStream in = StartTest.class.getResourceAsStream("/start_storage.json")) {
            assertTrue(in != null, "start_storage.json is missing");
            JsonObject json = JsonParser.parseReader(new InputStreamReader(in, StandardCharsets.UTF_8)).getAsJsonObject();
            CompoundTag tag = new CompoundTag();
            for (var entry : json.entrySet()) {
                if (entry.getValue().isJsonArray()) {
                    JsonArray values = entry.getValue().getAsJsonArray();
                    int[] ints = new int[values.size()];
                    for (int i = 0; i < ints.length; i++) {
                        ints[i] = values.get(i).getAsInt();
                    }
                    tag.putIntArray(entry.getKey(), ints);
                } else {
                    tag.putInt(entry.getKey(), entry.getValue().getAsInt());
                }
            }
            return tag;
        }
    }

    @Test
    void theWorldgenStorageDescribesTheCigarNotTheLegacySaucer() throws IOException {
        Start start = Start.parse(worldgen()).orElseThrow();
        assertNotEquals(Start.LEGACY.launchBox(), start.launchBox());
        assertNotEquals(Start.LEGACY.pod(), start.pod());
        assertTrue(start.cabin().isPresent() && start.cradle().isPresent() && start.screw().isPresent());
        Start.IntBox box = start.launchBox();
        assertTrue(box.contains(start.cradle().get()));
        assertTrue(Start.screwCells(start.screw().get()).stream().allMatch(box::contains));
        assertTrue(box.contains(start.cabin().get().min()) && box.contains(start.cabin().get().max()));
        assertFalse(box.contains(start.pod()));
    }

    private static CompoundTag full() {
        CompoundTag tag = new CompoundTag();
        tag.putInt("version", 1);
        tag.putIntArray("launch_box", new int[]{-12, -4, -6, 14, 9, 10});
        tag.putIntArray("cabin", new int[]{-8, 4, -3, 12, 8, 3});
        tag.putIntArray("cradle", new int[]{-8, 5, 0});
        tag.putIntArray("screw", new int[]{-11, 5, 0});
        tag.putIntArray("pod", new int[]{-16, -3, 0});
        tag.putIntArray("first_airlock", new int[]{575, -12, 127});
        return tag;
    }

    @Test
    void parsesEveryField() {
        Start start = Start.parse(full()).orElseThrow();
        assertEquals(new Start.IntBox(-12, -4, -6, 14, 9, 10), start.launchBox());
        assertEquals(Optional.of(new Start.IntBox(-8, 4, -3, 12, 8, 3)), start.cabin());
        assertEquals(Optional.of(new BlockPos(-8, 5, 0)), start.cradle());
        assertEquals(Optional.of(new BlockPos(-11, 5, 0)), start.screw());
        assertEquals(new BlockPos(-16, -3, 0), start.pod());
        assertEquals(new BlockPos(575, -12, 127), start.firstAirlock());
    }

    @Test
    void theOriginIsWhatTheBuildRecordedNotTheWorldSpawn() {
        CompoundTag tag = full();
        tag.putInt("x", 3);
        tag.putInt("y", -9);
        tag.putInt("z", -4);
        assertEquals(Optional.of(new BlockPos(3, -9, -4)), Start.parseOrigin(tag));
    }

    @Test
    void aWorldBuiltBeforeXAndZWereStoredIsAtZeroZero() {
        CompoundTag tag = full();
        tag.putInt("y", -9);
        assertEquals(Optional.of(new BlockPos(0, -9, 0)), Start.parseOrigin(tag));
    }

    @Test
    void withoutTheStartStorageThereIsNoOriginAndTheCallerFallsBackToTheWorldSpawn() {
        CompoundTag old = new CompoundTag();
        old.putInt("y", -10);
        assertTrue(Start.parseOrigin(old).isEmpty());
        assertTrue(Start.parseOrigin(new CompoundTag()).isEmpty());
        assertTrue(Start.parseOrigin(full()).isEmpty());
    }

    @Test
    void aWorldWithoutTheStorageHasNothingToParse() {
        CompoundTag old = new CompoundTag();
        old.putInt("y", -10);
        old.putByte("built", (byte) 1);
        assertTrue(Start.parse(old).isEmpty());
        assertTrue(Start.parse(new CompoundTag()).isEmpty());
    }

    @Test
    void aBrokenBoxIsTreatedAsMissing() {
        CompoundTag tag = full();
        tag.putIntArray("launch_box", new int[]{1, 2, 3});
        assertTrue(Start.parse(tag).isEmpty());
    }

    @Test
    void absentOptionalPartsFallBackToTheLegacyOnes() {
        CompoundTag tag = new CompoundTag();
        tag.putIntArray("launch_box", new int[]{0, 0, 0, 1, 1, 1});
        Start start = Start.parse(tag).orElseThrow();
        assertTrue(start.cabin().isEmpty());
        assertTrue(start.cradle().isEmpty());
        assertTrue(start.screw().isEmpty());
        assertEquals(Start.LEGACY.pod(), start.pod());
        assertEquals(Start.LEGACY.firstAirlock(), start.firstAirlock());
    }

    @Test
    void theLegacyStartIsTheOldSaucer() {
        assertEquals(new Start.IntBox(-13, -2, -14, 14, 8, 14), Start.LEGACY.launchBox());
        assertEquals(new BlockPos(-16, -1, 0), Start.LEGACY.pod());
        assertEquals(new BlockPos(575, -12, 127), Start.LEGACY.firstAirlock());
        assertTrue(Start.LEGACY.cradle().isEmpty() && Start.LEGACY.screw().isEmpty() && Start.LEGACY.cabin().isEmpty());
    }

    @Test
    void theBoxMovesWithTheSpawn() {
        Start.IntBox box = new Start.IntBox(-1, -2, -3, 4, 5, 6).offset(new BlockPos(10, 20, 30));
        assertEquals(new BlockPos(9, 18, 27), box.min());
        assertEquals(new BlockPos(14, 25, 36), box.max());
        assertTrue(box.contains(new BlockPos(9, 18, 27)));
        assertTrue(box.contains(new BlockPos(14, 25, 36)));
        assertFalse(box.contains(new BlockPos(15, 25, 36)));
    }

    @Test
    void theScrewIsNineDistinctCellsAcrossTheShip() {
        BlockPos centre = new BlockPos(-11, 5, 0);
        var cells = Start.screwCells(centre);
        assertEquals(Start.SCREW_BLADES, cells.size());
        assertEquals(Start.SCREW_BLADES, new HashSet<>(cells).size());
        assertTrue(cells.stream().allMatch(c -> c.getX() == centre.getX()));
        assertTrue(cells.contains(centre));
        assertTrue(cells.contains(new BlockPos(-11, 6, 1)) && cells.contains(new BlockPos(-11, 4, -1)));
    }
}
