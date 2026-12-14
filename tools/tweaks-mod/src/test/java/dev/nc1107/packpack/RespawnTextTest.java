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

    private static final String MARGIN = "The pressure outside will spare you for a minute.";
    private static final String WOKE = "You came to on the sea floor at the crash scar, in a fresh diving suit with a half-full backtank in your pack.";

    private static Optional<LaunchedSub.Launched> at(double x, double z, boolean live) {
        return Optional.of(new LaunchedSub.Launched(SHIP, Optional.of(new Vec3(x, -100, z)), live));
    }

    @Test
    void aSubThatNeverLaunchedIsFloodedWhereSheLies() {
        assertEquals("Your sub is flooded. " + WOKE + " Your sub is 18 blocks to the east, bearing 090.",
                RespawnText.wake(false, Optional.empty(), -18, 0, 0, 0));
        assertEquals("Your bed is under water. " + WOKE + " Your sub is 18 blocks to the east, bearing 090.",
                RespawnText.wake(true, Optional.empty(), -18, 0, 0, 0));
        assertEquals("Your sub is gone. Someone pulled you out of the water and brought you to a dome. " + MARGIN,
                RespawnText.dome(false, Optional.empty(), 0, 0));
    }

    @Test
    void afterTheLaunchTheMessageDoesNotCallTheSubFlooded() {
        String text = RespawnText.wake(false, at(300, -300, true), 0, 0, 0, 0);
        assertFalse(text.contains("flooded"));
        assertTrue(text.startsWith("Your sub launched and left this spot."));
        assertTrue(text.endsWith("Your sub is 424 blocks to the north-east, bearing 045."), text);
    }

    @Test
    void aShipThatIsNotLoadedWasLastSeenAndOneWithoutAPositionIsLost() {
        assertTrue(RespawnText.wake(false, at(0, 50, false), 0, 0, 0, 0).endsWith("Your sub was last seen 50 blocks to the south, bearing 180."));
        Optional<LaunchedSub.Launched> lost = Optional.of(new LaunchedSub.Launched(SHIP, Optional.empty(), false));
        assertTrue(RespawnText.wake(false, lost, 0, 0, 0, 0).endsWith("You cannot tell where your sub is."));
    }

    @Test
    void aNewcomerAfterTheLaunchIsToldTheSubLeftWithoutThem() {
        String text = RespawnText.arrival(at(300, -300, true), 0, 0);
        assertEquals("The sub has already launched. " + WOKE + " "
                + "Your sub is 424 blocks to the north-east, bearing 045." + RespawnText.KEYCARD, text);
        assertFalse(text.contains("flooded"));
        assertTrue(RespawnText.arrival(Optional.empty(), 0, 0).contains("backtank in your pack."));
    }

    @Test
    void aNewcomerTakenIntoTheCabinIsToldAboutTheirKeycard() {
        String text = RespawnText.arrivalInCabin();
        assertTrue(text.contains("came to in her cabin"));
        assertTrue(text.endsWith("keycard and the bearing to the first dome's airlock are in your pack."), text);
    }

    @Test
    void theDomeMessageGivesTheBearingFromTheDome() {
        assertEquals("Someone pulled you out of the water and brought you to a dome. Your sub is 100 blocks to the west, bearing 270. "
                + MARGIN, RespawnText.dome(false, at(-100, 0, true), 0, 0));
        assertTrue(RespawnText.dome(true, at(-100, 0, true), 0, 0).startsWith("Your bed is under water. Someone pulled"));
    }

    @Test
    void aPlayerTakenInByTheSubIsToldSoAndNotThatTheyWerePulledOut() {
        assertEquals("You came to in your sub.", RespawnText.sub(false));
        assertEquals("Your bed is under water. You came to in your sub.", RespawnText.sub(true));
    }

    @Test
    void aSubSeenLastNearTheDomeIsNamedByItsDistanceFromTheDome() {
        assertEquals("Your sub was last seen 1049 blocks to the south, bearing 184.", RespawnText.subLine(
                new LaunchedSub.Launched(SHIP, Optional.of(new Vec3(643 - 73.2, -40, -922 + 1046.4)), false), 643, -922));
    }
}
