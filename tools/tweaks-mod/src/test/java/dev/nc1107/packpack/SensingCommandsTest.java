package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.util.List;
import org.junit.jupiter.api.Test;

class SensingCommandsTest {

    @Test
    void aBlockIsSoftOnlyWhenEveryStateHasNoCollision() {
        assertTrue(SensingCommands.softBy(List.of(0, 0, 0), n -> n == 0));
        assertFalse(SensingCommands.softBy(List.of(0, 1, 0), n -> n == 0));
    }

    @Test
    void aBlockWithNoStatesIsNotCalledSoft() {
        assertFalse(SensingCommands.softBy(List.<Integer>of(), n -> true));
    }

    @Test
    void theListIsOneIdAToLineInAJsonArray() {
        assertEquals("[\n  \"a:x\",\n  \"b:y\"\n]\n", SensingCommands.render(List.of("a:x", "b:y")));
        assertEquals("[]\n", SensingCommands.render(List.of()));
    }
}
