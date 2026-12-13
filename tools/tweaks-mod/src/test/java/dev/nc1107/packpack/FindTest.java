package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.util.ArrayList;
import java.util.List;
import java.util.Optional;
import java.util.UUID;
import java.util.function.Function;
import net.minecraft.core.BlockPos;
import net.minecraft.nbt.CompoundTag;
import net.minecraft.nbt.DoubleTag;
import net.minecraft.nbt.ListTag;
import net.minecraft.world.phys.Vec3;
import org.junit.jupiter.api.Test;

class FindTest {

    private static ListTag position(double x, double y, double z) {
        ListTag list = new ListTag();
        list.add(DoubleTag.valueOf(x));
        list.add(DoubleTag.valueOf(y));
        list.add(DoubleTag.valueOf(z));
        return list;
    }

    private static CompoundTag sites(String... names) {
        CompoundTag site = new CompoundTag();
        for (String name : names) {
            site.putIntArray(name, new int[]{40, -110});
        }
        CompoundTag tag = new CompoundTag();
        tag.put("site", site);
        tag.put("barrel", new CompoundTag());
        return tag;
    }

    @Test
    void aLineGivesTheNameTheBlockTheDistanceAndTheDirection() {
        Find.Place place = Find.Place.at("survey_sub loot barrel", new BlockPos(42, -13, -110), new BlockPos(42, -12, -110), "");
        assertEquals("survey_sub loot barrel: 42 -13 -110, 110 blocks north", Find.line(place, 42.0, 0.0));
        assertEquals("survey_sub loot barrel: 42 -13 -110, 110 blocks south", Find.line(place, 42.0, -220.0));
        assertEquals("survey_sub loot barrel: 42 -13 -110, 1 block east", Find.line(place, 41.0, -110.0));
    }

    @Test
    void aLineOnTheCallersOwnBlockSaysRightHereAndTheNoteComesLast() {
        Find.Place place = Find.Place.at("first airlock", new BlockPos(5, -9, 5), new BlockPos(5, -9, 5), "a note");
        assertEquals("first airlock: 5 -9 5, right here (a note)", Find.line(place, 5.2, 5.4));
    }

    @Test
    void aPlaceWithoutAPositionSaysWhyAndNothingElse() {
        assertEquals("supply_skiff: queued, not placed yet", Find.line(Find.Place.unknown("supply_skiff", "queued, not placed yet"), 100, 100));
    }

    @Test
    void theClickStandsTheCallerOnTheMiddleOfTheBlockInTheOverworld() {
        assertEquals("/execute in minecraft:overworld run tp @s -3.5 -12 70.5", Find.teleportCommand(new BlockPos(-3, -12, 70)));
    }

    @Test
    void aWorldWhoseBuildsAreNotQueuedHasNoWreckSites() {
        List<Find.Place> places = Find.wrecks(new CompoundTag(), new CompoundTag());
        assertEquals(1, places.size());
        assertTrue(places.get(0).at().isEmpty());
        assertTrue(places.get(0).note().startsWith("not queued yet"));
    }

    @Test
    void aWorldQueuedBeforeSitesWereKeptSaysSoInsteadOfNotQueued() {
        CompoundTag flags = new CompoundTag();
        flags.putBoolean("queued", true);
        assertTrue(Find.wrecks(flags, new CompoundTag()).get(0).note().startsWith("queued before their sites"));
    }

    @Test
    void aQueuedWreckIsSaidToBeUnplacedWithItsPlannedSiteAndNoPositionToClick() {
        List<Find.Place> places = Find.wrecks(new CompoundTag(), sites("survey_sub"));
        assertEquals("survey_sub: queued, not placed yet, planned around 40 -110", Find.line(places.get(0), 0, 0));
        assertTrue(places.get(0).stand().isEmpty());
    }

    @Test
    void aPlacedWreckIsItsRecordedBarrelAndTheClickStandsAboveIt() {
        CompoundTag flags = new CompoundTag();
        flags.putBoolean("survey_sub", true);
        CompoundTag sites = sites("survey_sub", "supply_skiff");
        sites.getCompound("barrel").put("survey_sub", position(42.0, -13.0, -109.0));
        List<Find.Place> places = Find.wrecks(flags, sites);
        assertEquals(List.of("supply_skiff", "survey_sub loot barrel"), places.stream().map(Find.Place::name).toList());
        assertTrue(places.get(0).at().isEmpty(), "the skiff is not flagged built");
        assertEquals(Optional.of(new BlockPos(42, -13, -109)), places.get(1).at());
        assertEquals(Optional.of(new BlockPos(42, -12, -109)), places.get(1).stand());
    }

    @Test
    void aWreckPlacedBeforeBarrelsWereKeptIsSaidSo() {
        CompoundTag flags = new CompoundTag();
        flags.putBoolean("survey_sub", true);
        Find.Place place = Find.wrecks(flags, sites("survey_sub")).get(0);
        assertTrue(place.at().isEmpty());
        assertTrue(place.note().startsWith("placed, but its position was not kept"));
    }

    @Test
    void aBarrelPositionOfTheWrongShapeIsNotTrusted() {
        CompoundTag flags = new CompoundTag();
        flags.putBoolean("survey_sub", true);
        CompoundTag sites = sites("survey_sub");
        ListTag two = new ListTag();
        two.add(DoubleTag.valueOf(1));
        two.add(DoubleTag.valueOf(2));
        sites.getCompound("barrel").put("survey_sub", two);
        assertTrue(Find.wrecks(flags, sites).get(0).at().isEmpty());
    }

    @Test
    void aDomeIsItsCentreAndTheClickGoesToTheAirlock() {
        FirstAirlock.Dome dome = new FirstAirlock.Dome(new BlockPos(384, -13, 128), new BlockPos(319, -12, 128));
        Find.Place place = Find.dome("nearest dome", Optional.of(dome));
        assertEquals(Optional.of(new BlockPos(384, -13, 128)), place.at());
        assertEquals(Optional.of(new BlockPos(319, -12, 128)), place.stand());
        assertEquals("nearest dome: 384 -13 128, 384 blocks east (click goes to its airlock)", Find.line(place, 0, 128));
    }

    @Test
    void aWorldWithoutDomesSaysNoneWasFound() {
        assertTrue(Find.dome("first dome", Optional.empty()).at().isEmpty());
        assertTrue(Find.airlock(Optional.empty()).note().startsWith("not known"));
    }

    @Test
    void theStartIsItsOriginAndTheCrashScarUntilTheSubLaunches() {
        List<Find.Place> places = Find.start(new BlockPos(0, -10, 0), new BlockPos(-16, -11, 0), Optional.empty());
        assertEquals(List.of("start sub", "crash scar"), places.stream().map(Find.Place::name).toList());
        assertEquals(Optional.of(new BlockPos(-16, -11, 0)), places.get(1).at());
    }

    @Test
    void aLaunchedSubIsWhereShePassedLastAndTheCrashScarStaysPut() {
        UUID ship = UUID.randomUUID();
        List<Find.Place> seen = Find.start(new BlockPos(0, -10, 0), new BlockPos(-16, -11, 0),
                Optional.of(new LaunchedSub.Launched(ship, Optional.of(new Vec3(300.7, -40.2, -9.5)), false)));
        assertEquals(Optional.of(new BlockPos(300, -41, -10)), seen.get(0).at());
        assertTrue(seen.get(0).note().startsWith("launched"));
        List<Find.Place> lost = Find.start(new BlockPos(0, -10, 0), new BlockPos(-16, -11, 0),
                Optional.of(new LaunchedSub.Launched(ship, Optional.empty(), false)));
        assertTrue(lost.get(0).at().isEmpty());
        assertEquals(Optional.of(new BlockPos(-16, -11, 0)), lost.get(1).at());
    }

    private static Function<int[], Optional<FirstAirlock.Dome>> domesAt(List<BlockPos> centres, List<int[]> asked) {
        return point -> {
            asked.add(point);
            return centres.stream()
                    .filter(c -> Math.floorDiv(c.getX(), FirstAirlock.CELL) == Math.floorDiv(point[0], FirstAirlock.CELL)
                            && Math.floorDiv(c.getZ(), FirstAirlock.CELL) == Math.floorDiv(point[1], FirstAirlock.CELL))
                    .findFirst().map(c -> new FirstAirlock.Dome(c, c.offset(-65, 1, 0)));
        };
    }

    @Test
    void theNearestDomeToAPointIsFoundRoundThePointNotTheOrigin() {
        BlockPos nearOrigin = new BlockPos(128, -13, 128);
        BlockPos nearPlayer = new BlockPos(5248, -13, 5120);
        List<int[]> asked = new ArrayList<>();
        Optional<FirstAirlock.Dome> found = FirstAirlock.nearestTo(5100, 5000, domesAt(List.of(nearOrigin, nearPlayer), asked));
        assertEquals(Optional.of(nearPlayer), found.map(FirstAirlock.Dome::centre));
        assertEquals(Optional.of(nearOrigin), FirstAirlock.nearestTo(0, 0, domesAt(List.of(nearOrigin, nearPlayer), new ArrayList<>()))
                .map(FirstAirlock.Dome::centre));
    }

    @Test
    void aDomeInAnAdjacentCellCanBeNearerThanTheOneInThePlayersCell() {
        BlockPos own = new BlockPos(128 - 8, -13, 128 - 8);
        BlockPos next = new BlockPos(384 + 8, -13, 128);
        Optional<FirstAirlock.Dome> found = FirstAirlock.nearestTo(250, 128, domesAt(List.of(own, next), new ArrayList<>()));
        assertEquals(Optional.of(own), found.map(FirstAirlock.Dome::centre), "250 is 130 from 120 and 142 from 392");
        found = FirstAirlock.nearestTo(280, 128, domesAt(List.of(own, next), new ArrayList<>()));
        assertEquals(Optional.of(next), found.map(FirstAirlock.Dome::centre));
    }
}
