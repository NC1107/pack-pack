package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.util.HashMap;
import java.util.List;
import java.util.Map;
import net.minecraft.core.BlockPos;
import org.junit.jupiter.api.Test;

class PressureRuleTest {

    private static final int SEA = 200;
    private static final int FLOOR = 0;

    /** A column of sea over a sand floor, with blocks set into it by name. */
    private static final class Sea implements PressureRule.Cells {
        final Map<BlockPos, String> blocks = new HashMap<>();
        final Map<String, Integer> ratings = new HashMap<>(Map.of("sand", 50, "door", 49, "relic", 400, "relic_door", 400));

        void set(int x, int y, int z, String block) {
            blocks.put(new BlockPos(x, y, z), block);
        }

        private String at(BlockPos pos) {
            String named = blocks.get(pos);
            if (named != null) {
                return named;
            }
            return pos.getY() < FLOOR ? "sand" : pos.getY() < SEA ? "water" : "air";
        }

        @Override
        public boolean dry(BlockPos pos) {
            return switch (at(pos)) {
                case "air", "door", "relic_door", "dome", "farmland" -> true;
                default -> false;
            };
        }

        @Override
        public boolean air(BlockPos pos) {
            return at(pos).equals("air");
        }

        @Override
        public boolean water(BlockPos pos) {
            return at(pos).equals("water");
        }

        @Override
        public boolean sea(BlockPos pos) {
            return PressureRule.inSeaColumn(this, pos, 3);
        }

        @Override
        public int rating(BlockPos pos) {
            return ratings.getOrDefault(at(pos), 0);
        }

        @Override
        public boolean dome(BlockPos pos) {
            return at(pos).equals("dome");
        }

        /** Two cells of air in a shell of the given block, a person's height. */
        void box(int x, int y, int z, String wall) {
            for (int dx = -1; dx <= 1; dx++) {
                for (int dy = -1; dy <= 2; dy++) {
                    for (int dz = -1; dz <= 1; dz++) {
                        boolean inside = dx == 0 && dz == 0 && (dy == 0 || dy == 1);
                        set(x + dx, y + dy, z + dz, inside ? "air" : wall);
                    }
                }
            }
        }
    }

    private static PressureRule.Verdict atEye(Sea sea, int x, int y, int z) {
        return PressureRule.check(sea, new BlockPos(x, y, z), SEA, PressureRule.POCKET_CAP);
    }

    @Test
    void aBoxOfSandAtDepthBreaksAroundItsTwoCellsOfAirAndFloods() {
        Sea sea = new Sea();
        sea.box(0, 20, 0, "sand");
        PressureRule.Verdict verdict = atEye(sea, 0, 21, 0);
        assertTrue(verdict.enclosed());
        assertEquals(2, verdict.pocket().size());
        assertEquals(10, verdict.breaks().size(), "four sides and one end of each cell");
        assertTrue(verdict.flood());
    }

    @Test
    void aBoxOfRatedPlatingHolds() {
        Sea sea = new Sea();
        sea.box(0, 20, 0, "relic");
        PressureRule.Verdict verdict = atEye(sea, 0, 21, 0);
        assertTrue(verdict.enclosed());
        assertTrue(verdict.breaks().isEmpty());
        assertFalse(verdict.flood());
    }

    @Test
    void oneWeakBlockInARatedBoxFloodsIt() {
        Sea sea = new Sea();
        sea.box(0, 20, 0, "relic");
        sea.set(1, 20, 0, "sand");
        PressureRule.Verdict verdict = atEye(sea, 0, 21, 0);
        assertEquals(List.of(new BlockPos(1, 20, 0)), verdict.breaks());
        assertTrue(verdict.flood());
    }

    @Test
    void aBoxHoldsWhereTheSandIsRatedForTheDepth() {
        Sea sea = new Sea();
        sea.box(0, 170, 0, "sand");
        PressureRule.Verdict verdict = atEye(sea, 0, 171, 0);
        assertTrue(verdict.enclosed());
        assertFalse(verdict.flood(), "30 m of water, sand is good for 50");
    }

    @Test
    void aWoodenDoorInOpenWaterBreaksAtDepth() {
        Sea sea = new Sea();
        sea.set(5, 1, 5, "door");
        sea.set(5, 2, 5, "door");
        PressureRule.Verdict verdict = atEye(sea, 5, 2, 5);
        assertTrue(verdict.enclosed());
        assertEquals(List.of(new BlockPos(5, 1, 5), new BlockPos(5, 2, 5)), verdict.breaks());
        assertTrue(verdict.flood());
    }

    @Test
    void aRelicDoorHoldsBecauseItIsRated() {
        Sea sea = new Sea();
        sea.set(5, 1, 5, "relic_door");
        sea.set(5, 2, 5, "relic_door");
        assertFalse(atEye(sea, 5, 2, 5).flood());
    }

    @Test
    void aWoodenDoorInsideARatedRoomThatTouchesNoWaterStays() {
        Sea sea = new Sea();
        sea.box(0, 20, 0, "relic");
        sea.set(0, 20, 0, "door");
        sea.set(0, 21, 0, "door");
        assertFalse(atEye(sea, 0, 21, 0).flood());
    }

    @Test
    void aBurrowFloodsWhenWeakSandRunsToTheSeaWithinReach() {
        Sea sea = new Sea();
        sea.set(0, -4, 0, "air");
        sea.set(0, -5, 0, "air");
        PressureRule.Verdict verdict = atEye(sea, 0, -4, 0);
        assertTrue(verdict.enclosed());
        assertTrue(verdict.breaks().isEmpty(), "no wall touches the water");
        assertTrue(verdict.flood(), "the floor's top sand is 4 blocks from the pocket");
    }

    @Test
    void aBurrowDeeperThanTheReachHolds() {
        Sea sea = new Sea();
        sea.set(0, -20, 0, "air");
        sea.set(0, -21, 0, "air");
        assertFalse(atEye(sea, 0, -20, 0).flood());
    }

    @Test
    void aRoomInsideAnAirFilledDomeIsNotTheSeasBusiness() {
        Sea sea = new Sea();
        for (int x = -5; x <= 5; x++) {
            for (int y = 19; y <= 26; y++) {
                for (int z = -5; z <= 5; z++) {
                    sea.set(x, y, z, "air");
                }
            }
        }
        sea.box(0, 21, 0, "sand");
        PressureRule.Verdict verdict = atEye(sea, 0, 22, 0);
        assertTrue(verdict.enclosed());
        assertTrue(verdict.breaks().isEmpty());
        assertFalse(verdict.flood());
    }

    @Test
    void aBoxBiggerThanTheCapStillBreaksItsNearestWeakWalls() {
        Sea sea = new Sea();
        for (int x = -1; x <= 8; x++) {
            for (int z = -1; z <= 8; z++) {
                for (int y = 19; y <= 22; y++) {
                    boolean inside = x >= 0 && x <= 7 && z >= 0 && z <= 7 && (y == 20 || y == 21);
                    sea.set(x, y, z, inside ? "air" : "sand");
                }
            }
        }
        PressureRule.Verdict verdict = PressureRule.check(sea, new BlockPos(0, 21, 0), SEA, 10);
        assertTrue(verdict.enclosed());
        assertFalse(verdict.breaks().isEmpty(), "the walls beside the first cells give way");
        assertTrue(verdict.flood());
        assertTrue(verdict.breaks().stream().allMatch(b -> b.getX() <= 3 && b.getZ() <= 3), "only the walls near the player");
    }

    @Test
    void aHallWhoseNearWallsTouchNoWaterIsLeftAlone() {
        Sea sea = new Sea();
        for (int x = 0; x < 20; x++) {
            for (int z = 0; z < 20; z++) {
                sea.set(x, 20, z, "air");
            }
        }
        PressureRule.Verdict verdict = atEye(sea, 10, 20, 10);
        assertFalse(verdict.flood());
    }

    @Test
    void aTubeThatTouchesADomeAirlockIsNeverFlooded() {
        Sea sea = new Sea();
        sea.box(0, 20, 0, "sand");
        sea.set(1, 20, 0, "dome");
        PressureRule.Verdict verdict = atEye(sea, 0, 21, 0);
        assertTrue(verdict.breaks().isEmpty());
        assertFalse(verdict.flood());
    }

    @Test
    void aFarmsWaterInARatedRoomIsNotTheSea() {
        Sea sea = new Sea();
        for (int x = -2; x <= 2; x++) {
            for (int y = 19; y <= 23; y++) {
                for (int z = -2; z <= 2; z++) {
                    boolean shell = Math.abs(x) == 2 || Math.abs(z) == 2 || y == 19 || y == 23;
                    sea.set(x, y, z, shell ? "relic" : "air");
                }
            }
        }
        sea.set(1, 20, 1, "water");
        sea.set(1, 20, 0, "farmland");
        sea.set(0, 20, 1, "farmland");
        PressureRule.Verdict verdict = atEye(sea, 0, 21, 0);
        assertTrue(verdict.enclosed());
        assertTrue(verdict.breaks().isEmpty(), "the farmland beside its own water stays");
        assertFalse(verdict.flood());
    }

    @Test
    void farmlandBesideTheOpenSeaGivesWay() {
        Sea sea = new Sea();
        sea.box(0, 20, 0, "relic");
        sea.set(1, 20, 0, "farmland");
        PressureRule.Verdict verdict = atEye(sea, 0, 21, 0);
        assertEquals(List.of(new BlockPos(1, 20, 0)), verdict.breaks());
        assertTrue(verdict.flood());
    }

    @Test
    void aBackTankSealedInAStoneBoxIsJudgedFromItsOwnCell() {
        Sea sea = new Sea();
        sea.box(0, 20, 0, "stone");
        sea.set(0, 20, 0, "door");
        PressureRule.Verdict verdict = atEye(sea, 0, 20, 0);
        assertTrue(verdict.enclosed());
        assertTrue(verdict.flood());
        assertTrue(verdict.pocket().contains(new BlockPos(0, 20, 0)), "the tank's own cell floods with the box");
    }

    @Test
    void aPocketOpenToTheSkyIsNotEnclosed() {
        assertFalse(atEye(new Sea(), 0, SEA + 3, 0).enclosed());
    }

    @Test
    void anEyeInWaterIsNotInAPocket() {
        assertFalse(atEye(new Sea(), 0, 20, 0).enclosed());
    }
}
