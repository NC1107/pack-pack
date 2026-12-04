package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;
import org.joml.Quaterniond;
import org.joml.Vector3d;
import org.junit.jupiter.api.Test;

class LookTest {
    private static LookCells.Probe cell(String block, boolean collides, boolean water, boolean lava, boolean climbable, boolean openable) {
        return new LookCells.Probe(true, block, collides, water, lava, climbable, openable, false);
    }

    private static LookCells.Probe open(String block, boolean collides, boolean water, boolean climbable) {
        return new LookCells.Probe(true, block, collides, water, false, climbable, true, true);
    }

    @Test
    void anEmptyCellIsAirAndAWetOneIsWater() {
        assertEquals('a', LookCells.classify(cell("minecraft:air", false, false, false, false, false)));
        assertEquals('w', LookCells.classify(cell("minecraft:water", false, true, false, false, false)));
        assertEquals('w', LookCells.classify(cell("minecraft:kelp", false, true, false, false, false)));
    }

    @Test
    void aCellWithACollisionShapeIsSolidEvenWhenWaterlogged() {
        assertEquals('s', LookCells.classify(cell("minecraft:stone", true, false, false, false, false)));
        assertEquals('s', LookCells.classify(cell("minecraft:oak_slab", true, true, false, false, false)));
    }

    @Test
    void shutDoorsAndOtherOpenablesAreDoors() {
        assertEquals('d', LookCells.classify(cell("minecraft:iron_door", true, false, false, false, true)));
        assertEquals('d', LookCells.classify(cell("minecraft:oak_trapdoor", false, false, false, false, true)));
    }

    /** A playtest's goto clicked the sub's open airlock door and hatch shut again and gave up with door_stuck. */
    @Test
    void anOpenDoorIsAWayThroughAsItStands() {
        assertEquals('a', LookCells.classify(open("minecraft:oak_door", true, false, false)));
        assertEquals('w', LookCells.classify(open("minecraft:oak_door", true, true, false)));
        assertEquals('w', LookCells.classify(open("minecraft:oak_trapdoor", true, true, false)));
        assertEquals('c', LookCells.classify(open("minecraft:oak_trapdoor", true, false, true)));
    }

    @Test
    void ladderLikeBlocksAreClimbableAndBeatSolid() {
        assertEquals('c', LookCells.classify(cell("minecraft:ladder", false, false, false, true, false)));
        assertEquals('c', LookCells.classify(cell("minecraft:scaffolding", true, false, false, true, false)));
    }

    @Test
    void lavaAndHarmfulBlocksAreDangerAndBeatEverythingButUnloaded() {
        assertEquals('x', LookCells.classify(cell("minecraft:lava", false, false, true, false, false)));
        assertEquals('x', LookCells.classify(cell("minecraft:magma_block", true, false, false, false, false)));
        assertEquals('x', LookCells.classify(cell("minecraft:fire", false, false, false, false, false)));
        assertEquals('x', LookCells.classify(cell("minecraft:cactus", true, false, false, false, false)));
        assertEquals('?', LookCells.classify(new LookCells.Probe(false, "minecraft:lava", false, false, true, false, false, false)));
    }

    @Test
    void theLegendNamesEveryCharacterTheClassificationCanReturn() {
        assertEquals(List.of("a", "w", "s", "d", "c", "x", "?"), List.copyOf(LookCells.legend().keySet()));
    }

    @Test
    void theBlocksWorthNamingAreTheFurnitureAndTheModsOwnBlocksExceptThePlating() {
        for (String id : List.of("minecraft:lectern", "minecraft:red_bed", "create:black_seat", "minecraft:iron_door", "minecraft:oak_trapdoor",
                "minecraft:chest", "minecraft:trapped_chest", "minecraft:barrel", "packpack_tweaks:relic_helm", "packpack_tweaks:relic_computer")) {
            assertTrue(LookCells.notable(id), id);
        }
        for (String id : List.of("minecraft:stone", "minecraft:furnace", "packpack_tweaks:relic_hull", "packpack_tweaks:relic_glass",
                "minecraft:water", "minecraft:glass_pane")) {
            assertFalse(LookCells.notable(id), id);
        }
    }

    @Test
    void layersGoFromLowestHeightWithRowsByZAndCharactersByX() {
        List<LookGrid.Layer> layers = LookGrid.layers(1, (dx, dy, dz) -> (char) ('0' + (dy + 1) * 9 + (dz + 1) * 3 + (dx + 1)));
        assertEquals(3, layers.size());
        assertEquals(List.of(-1, 0, 1), layers.stream().map(LookGrid.Layer::dy).toList());
        assertEquals(List.of("012", "345", "678"), layers.get(0).rows());
        assertEquals(List.of("9:;", "<=>", "?@A"), layers.get(1).rows());
        assertEquals("012", layers.get(0).rows().get(0), "first row is dz -1, first character dx -1");
    }

    @Test
    void aGridOfRadiusRIsTwoRPlusOneInEveryDirection() {
        List<LookGrid.Layer> layers = LookGrid.layers(LookGrid.MAX_RADIUS, (dx, dy, dz) -> 'a');
        assertEquals(17, layers.size());
        assertTrue(layers.stream().allMatch(l -> l.rows().size() == 17 && l.rows().stream().allMatch(r -> r.length() == 17)));
    }

    @Test
    void theWorldFrameIsThePlayersOwnPosition() {
        assertEquals(new LookFrame.Cell(3, -14, -2), LookFrame.feetCell(new Vector3d(3.5, -14.0, -1.2), null));
    }

    @Test
    void aPlayerStandingOnAFloorIsInTheCellAboveIt() {
        assertEquals(-14, LookFrame.feetCell(new Vector3d(0.5, -14.0, 0.5)).y());
        assertEquals(-15, LookFrame.feetCell(new Vector3d(0.5, -14.5, 0.5)).y());
    }

    @Test
    void aShipFrameCellIsThePositionTakenThroughTheInversePoseOfAFakeShip() {
        Vector3d shipPos = new Vector3d(100, -50, 200);
        Quaterniondu turned = new Quaterniondu(new Quaterniond().rotateY(Math.PI / 2));
        Vector3d inPlot = new Vector3d(1000.5, 40.0, 2000.5);
        Vector3d world = turned.apply(new Vector3d(inPlot)).add(shipPos);
        LookFrame.Cell cell = LookFrame.feetCell(world, w -> turned.inverse(w.sub(shipPos)));
        assertEquals(new LookFrame.Cell(1000, 40, 2000), cell);
    }

    /** A rotation and its inverse, standing in for a ship's pose, which only the game can build. */
    private record Quaterniondu(Quaterniond q) {
        Vector3d apply(Vector3d v) {
            return q.transform(v);
        }

        Vector3d inverse(Vector3d v) {
            return new Quaterniond(q).invert().transform(v);
        }
    }

    @Test
    void theReportCarriesEveryKeyAndNamesTheFrame() {
        LookReport.Notable lectern = new LookReport.Notable("minecraft:lectern", new int[]{7, -14, 3});
        JsonObject world = JsonParser.parseString(LookReport.line(LookReport.json(2400, "Agent1", null, new LookFrame.Cell(4, -14, 0), false, 1,
                LookGrid.layers(1, (dx, dy, dz) -> 'a'), List.of(lectern))).substring(LookReport.PREFIX.length())).getAsJsonObject();
        for (String key : List.of("tick", "player", "frame", "ship", "feet", "eye_in_water", "radius", "layers", "legend", "notable")) {
            assertTrue(world.has(key), key);
        }
        assertEquals("world", world.get("frame").getAsString());
        assertTrue(world.get("ship").isJsonNull());
        assertEquals("minecraft:lectern", world.getAsJsonArray("notable").get(0).getAsJsonObject().get("id").getAsString());
        assertEquals(3, world.getAsJsonArray("layers").size());
        assertEquals(-1, world.getAsJsonArray("layers").get(0).getAsJsonObject().get("dy").getAsInt());

        LookReport.ShipPose ship = new LookReport.ShipPose("aa0a925d-9ebf-4688-aecb-63d15d28c25e", new double[]{1, 2, 3}, new double[]{0, 0, 0, 1});
        JsonObject onShip = JsonParser.parseString(LookReport.line(LookReport.json(2400, "Agent1", ship, new LookFrame.Cell(4, -14, 0), true, 1,
                LookGrid.layers(1, (dx, dy, dz) -> 'a'), List.of())).substring(LookReport.PREFIX.length())).getAsJsonObject();
        assertEquals("ship", onShip.get("frame").getAsString());
        assertEquals(4, onShip.getAsJsonObject("ship").getAsJsonObject("pose").getAsJsonArray("quat").size());
        assertTrue(onShip.get("eye_in_water").getAsBoolean());
    }

    @Test
    void theLinesTheModWritesAreExactlyThoseTheEngineTestsParse() throws IOException {
        String dir = System.getProperty("packpack.e2eFixtures");
        assertTrue(dir != null, "build.gradle sets packpack.e2eFixtures to tests/e2e/fixtures");
        List<String> fixture = Files.readAllLines(Path.of(dir, "pplook_lines.log")).stream().map(l -> l.substring(l.indexOf("]: ") + 3)).toList();
        List<LookGrid.Layer> layers = LookGrid.layers(1, (dx, dy, dz) -> dy < 0 ? 's' : dx == 1 && dy == 0 && dz == 1 ? 'd' : 'a');
        LookReport.ShipPose ship = new LookReport.ShipPose("aa0a925d-9ebf-4688-aecb-63d15d28c25e", new double[]{1012.5, -90.0, 2001.5},
                new double[]{0.0, 0.0, 0.0, 1.0});
        assertEquals(fixture.get(0), LookReport.line(LookReport.json(2400, "Agent1", null, new LookFrame.Cell(4, -14, 0), false, 1, layers,
                List.of(new LookReport.Notable("minecraft:lectern", new int[]{5, -14, 1})))));
        assertEquals(fixture.get(1), LookReport.line(LookReport.json(2500, "Agent1", ship, new LookFrame.Cell(1004, -14, 2000), true, 1, layers,
                List.of(new LookReport.Notable("minecraft:lectern", new int[]{1005, -14, 2001})))));
        assertEquals(fixture.get(2), FairMode.line(2600, "Agent1", "gamemode creative"));
    }

    @Test
    void onlyATaggedPlayersCommandIsBlockedAndOnlyWhileFairIsOn() {
        assertTrue(FairMode.blocks(true, true, true));
        assertFalse(FairMode.blocks(false, true, true));
        assertFalse(FairMode.blocks(true, false, true), "RCON and the console have no player as their source");
        assertFalse(FairMode.blocks(true, true, false), "an untagged player is not an agent");
    }

    @Test
    void aFairLineIsThePrefixAndOneJsonObject() {
        String line = FairMode.line(2400, "Agent1", "gamemode creative");
        assertTrue(line.startsWith("PPFAIR {"));
        JsonObject json = JsonParser.parseString(line.substring(FairMode.PREFIX.length())).getAsJsonObject();
        assertEquals(2400, json.get("tick").getAsInt());
        assertEquals("Agent1", json.get("player").getAsString());
        assertEquals("gamemode creative", json.get("command").getAsString());
        assertFalse(line.contains("\n"));
    }
}
