package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertEquals;

import org.junit.jupiter.api.Test;

class TitleMenuTest {

    /** The NeoForge menu at a 240 pixel high GUI: rows at 108, 132, 156 (Realms), 180 (Mods), Options at 204. */
    private static final int REALMS = 156;
    private static final int OPTIONS = 204;

    @Test
    void theRowsAboveRealmsStay() {
        assertEquals(108, TitleMenu.raised(108, REALMS, OPTIONS));
        assertEquals(132, TitleMenu.raised(132, REALMS, OPTIONS));
    }

    @Test
    void iconsBesideTheRealmsRowStay() {
        assertEquals(REALMS, TitleMenu.raised(REALMS, REALMS, OPTIONS));
    }

    @Test
    void theModsRowFillsTheHole() {
        assertEquals(REALMS, TitleMenu.raised(180, REALMS, OPTIONS));
    }

    @Test
    void theOptionsRowAndItsIconsMoveUpOneRow() {
        assertEquals(OPTIONS - TitleMenu.ROW, TitleMenu.raised(OPTIONS, REALMS, OPTIONS));
    }

    @Test
    void theCopyrightLineAtTheBottomKeepsItsPlace() {
        assertEquals(230, TitleMenu.raised(230, REALMS, OPTIONS));
    }
}
