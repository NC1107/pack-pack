package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertEquals;

import org.junit.jupiter.api.Test;

class SchoolingFishTest {
    @Test
    void aSchoolIsTheModsSizeTimesTheFactor() {
        assertEquals(5 * SchoolingFish.SCHOOL_SIZE_FACTOR, SchoolingFish.biggerSchool(5));
        assertEquals(12 * SchoolingFish.SCHOOL_SIZE_FACTOR, SchoolingFish.biggerSchool(12));
    }
}
