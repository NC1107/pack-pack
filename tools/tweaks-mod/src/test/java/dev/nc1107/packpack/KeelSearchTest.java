package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertEquals;

import org.junit.jupiter.api.Test;

class KeelSearchTest {
    @Test
    void aShipThatComesBackIsFound() {
        KeelSearch search = new KeelSearch(100);
        assertEquals(KeelSearch.Outcome.SEARCHING, search.step(101, false, false));
        assertEquals(KeelSearch.Outcome.FOUND, search.step(105, true, true));
    }

    @Test
    void aShipThatIsNotLoadedIsNotGoneBeforeHerChunksHaveHadTheirTime() {
        KeelSearch search = new KeelSearch(0);
        assertEquals(KeelSearch.Outcome.SEARCHING, search.step(10, false, true));
        assertEquals(KeelSearch.Outcome.SEARCHING, search.step(10 + KeelSearch.CONFIRM_TICKS - 1, false, true));
        assertEquals(KeelSearch.Outcome.GONE, search.step(10 + KeelSearch.CONFIRM_TICKS, false, true));
    }

    @Test
    void chunksThatNeverLoadLeaveTheAnswerUnknown() {
        KeelSearch search = new KeelSearch(0);
        for (long tick = 1; tick < KeelSearch.GIVE_UP_TICKS; tick++) {
            assertEquals(KeelSearch.Outcome.SEARCHING, search.step(tick, false, false));
        }
        assertEquals(KeelSearch.Outcome.GAVE_UP, search.step(KeelSearch.GIVE_UP_TICKS, false, false));
    }

    @Test
    void chunksThatDropOutStartTheWaitAgain() {
        KeelSearch search = new KeelSearch(0);
        search.step(10, false, true);
        search.step(40, false, false);
        assertEquals(KeelSearch.Outcome.SEARCHING, search.step(10 + KeelSearch.CONFIRM_TICKS, false, true));
        assertEquals(KeelSearch.Outcome.GONE, search.step(10 + 2 * KeelSearch.CONFIRM_TICKS, false, true));
    }

    @Test
    void aShipFoundAtTheLastMomentBeatsTheVerdict() {
        KeelSearch search = new KeelSearch(0);
        search.step(0, false, true);
        assertEquals(KeelSearch.Outcome.FOUND, search.step(KeelSearch.CONFIRM_TICKS, true, true));
    }
}
