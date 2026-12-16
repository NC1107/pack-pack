package dev.nc1107.packpack;

import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

class PregenAreaTest {
    @Test
    void holdsTheStartAndTheDomeWithWhatIsSeenFromEither() {
        PregenArea area = PregenArea.between(0, 0, 640, 128, 80);
        assertTrue(area.contains(-PregenArea.MARGIN, -PregenArea.MARGIN));
        assertTrue(area.contains(640 + 80 + PregenArea.MARGIN, 128 + 80 + PregenArea.MARGIN));
        assertFalse(area.contains(640 + 80 + PregenArea.MARGIN + 1, 128));
    }

    @Test
    void doesNotDependOnWhichSideTheDomeIs() {
        PregenArea area = PregenArea.between(0, 0, -640, -128, 80);
        assertTrue(area.contains(PregenArea.MARGIN, PregenArea.MARGIN));
        assertTrue(area.contains(-640 - 80 - PregenArea.MARGIN, -128 - 80 - PregenArea.MARGIN));
    }
}
