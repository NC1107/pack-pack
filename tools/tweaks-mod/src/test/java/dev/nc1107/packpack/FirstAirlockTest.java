package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import net.minecraft.core.BlockPos;
import net.minecraft.nbt.CompoundTag;
import org.junit.jupiter.api.Test;

class FirstAirlockTest {

    private static FirstAirlock.Dome dome(int x, int z) {
        BlockPos centre = new BlockPos(x, -13, z);
        return new FirstAirlock.Dome(centre, centre.offset(-65, 1, 0));
    }

    /** What Lost Cities answers: the dome of the 256 block cell around a position, if the cell has one. */
    private static java.util.function.Function<int[], Optional<FirstAirlock.Dome>> world(List<FirstAirlock.Dome> domes, List<int[]> asked) {
        Map<String, FirstAirlock.Dome> byCell = new java.util.HashMap<>();
        for (FirstAirlock.Dome dome : domes) {
            byCell.put(Math.floorDiv(dome.centre().getX(), FirstAirlock.CELL) + "," + Math.floorDiv(dome.centre().getZ(), FirstAirlock.CELL), dome);
        }
        return point -> {
            asked.add(point);
            return Optional.ofNullable(byCell.get(Math.floorDiv(point[0], FirstAirlock.CELL) + "," + Math.floorDiv(point[1], FirstAirlock.CELL)));
        };
    }

    @Test
    void theNearestDomeWinsEvenWhenItsRingComesLater() {
        FirstAirlock.Dome diagonal = dome(384, 384);
        FirstAirlock.Dome onTheAxis = dome(640, 128);
        List<int[]> asked = new ArrayList<>();
        Optional<FirstAirlock.Dome> found = FirstAirlock.nearest(world(List.of(diagonal, onTheAxis), asked));
        assertEquals(Optional.of(diagonal), found, "ring 1's diagonal cell is 543 blocks out, the axis dome of ring 2 is 652");
        assertEquals(Optional.of(onTheAxis), FirstAirlock.nearest(world(List.of(onTheAxis), new ArrayList<>())));
    }

    @Test
    void aFartherRingIsReadWhenItsCellsCouldStillBeCloser() {
        FirstAirlock.Dome nearRing = dome(1152, 1152);
        FirstAirlock.Dome farAxis = dome(1280, 128);
        assertEquals(Optional.of(farAxis), FirstAirlock.nearest(world(List.of(nearRing, farAxis), new ArrayList<>())),
                "the axis dome of ring 5 is 1280 blocks out, the diagonal of ring 4 is 1629");
    }

    @Test
    void theSearchStopsOnceNoFurtherCellCanBeCloser() {
        List<int[]> asked = new ArrayList<>();
        FirstAirlock.nearest(world(List.of(dome(640, 128)), asked));
        int farthest = asked.stream().mapToInt(p -> Math.max(Math.abs(p[0] - FirstAirlock.CELL_MIDDLE), Math.abs(p[1] - FirstAirlock.CELL_MIDDLE))).max().orElse(0);
        assertTrue(farthest <= 3 * FirstAirlock.CELL, "a dome 652 blocks out ends the search by ring 3, not at the ring cap: " + farthest);
    }

    @Test
    void aWorldWithoutDomesHasNoAirlock() {
        assertEquals(Optional.empty(), FirstAirlock.nearest(point -> Optional.empty()));
    }

    @Test
    void theStoredAirlockIsAnAbsoluteThreeIntArray() {
        CompoundTag tag = new CompoundTag();
        assertEquals(Optional.empty(), FirstAirlock.parse(tag));
        tag.putIntArray(FirstAirlock.KEY, new int[]{574, -12, 132});
        assertEquals(Optional.of(new BlockPos(574, -12, 132)), FirstAirlock.parse(tag));
        tag.putIntArray(FirstAirlock.KEY, new int[]{574, -12});
        assertEquals(Optional.empty(), FirstAirlock.parse(tag));
    }
}
