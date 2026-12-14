package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.util.List;
import org.junit.jupiter.api.Test;

class ShortcutGateTest {
    @Test
    void theTeleportShortcutsAreShut() {
        for (String name : List.of("home", "tpa", "tpr", "back", "warp", "setwarp")) {
            assertTrue(ShortcutGate.shut(List.of(name, "x")), name);
        }
    }

    @Test
    void everythingElseIsLeftAlone() {
        assertFalse(ShortcutGate.shut(List.of("packpack", "agent")));
        assertFalse(ShortcutGate.shut(List.of("tp")));
        assertFalse(ShortcutGate.shut(List.of()));
    }
}
