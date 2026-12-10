package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.util.Optional;
import java.util.UUID;
import net.minecraft.world.phys.Vec3;
import org.junit.jupiter.api.Test;

class RespawnTextTest {
    private static final UUID SHIP = UUID.fromString("00000000-0000-0000-0000-000000000001");

    private static Optional<LaunchedSub.Launched> at(double x, double z, boolean live) {
        return Optional.of(new LaunchedSub.Launched(SHIP, Optional.of(new Vec3(x, -100, z)), live));
    }

    @Test
    void aSubThatNeverLaunchedIsFloodedWhereSheLies() {
        assertEquals("Your sub is flooded. You came to in the escape pod beside it.",
                RespawnText.pod(false, Optional.empty(), -18, 0));
        assertEquals("Your bed is under water. You came to in the escape pod beside your sub.",
                RespawnText.pod(true, Optional.empty(), -18, 0));
        assertEquals("Your sub is gone. Someone pulled you out of the water and brought you to a dome.",
                RespawnText.dome(false, Optional.empty(), 0, 0));
    }

    @Test
    void afterTheLaunchTheMessageDoesNotCallTheSubFlooded() {
        String text = RespawnText.pod(false, at(300, -300, true), 0, 0);
        assertFalse(text.contains("flooded"));
        assertTrue(text.startsWith("Your sub launched and left this spot."));
        assertTrue(text.endsWith("Your sub is 424 blocks to the north-east, bearing 045."), text);
    }

    @Test
    void aShipThatIsNotLoadedWasLastSeenAndOneWithoutAPositionIsLost() {
        assertTrue(RespawnText.pod(false, at(0, 50, false), 0, 0).endsWith("Your sub was last seen 50 blocks to the south, bearing 180."));
        Optional<LaunchedSub.Launched> lost = Optional.of(new LaunchedSub.Launched(SHIP, Optional.empty(), false));
        assertTrue(RespawnText.pod(false, lost, 0, 0).endsWith("You cannot tell where your sub is."));
    }

    @Test
    void aNewcomerAfterTheLaunchIsToldTheSubLeftWithoutThem() {
        String text = RespawnText.arrival(at(300, -300, true), 0, 0);
        assertEquals("The sub has already launched. You came to in the escape pod, with a diving suit and a half-full backtank. "
                + "Your sub is 424 blocks to the north-east, bearing 045.", text);
        assertFalse(text.contains("flooded"));
        assertTrue(RespawnText.arrival(Optional.empty(), 0, 0).endsWith("a half-full backtank."));
    }

    @Test
    void theDomeMessageGivesTheBearingFromTheDome() {
        assertEquals("Someone pulled you out of the water and brought you to a dome. Your sub is 100 blocks to the west, bearing 270.",
                RespawnText.dome(false, at(-100, 0, true), 0, 0));
        assertTrue(RespawnText.dome(true, at(-100, 0, true), 0, 0).startsWith("Your bed is under water. Someone pulled"));
    }
}
