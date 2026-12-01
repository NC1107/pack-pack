package dev.nc1107.packpack;

import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.assertEquals;

class RatioLeaseTest {
    @Test
    void aSealNobodyHasAskedAnythingOfRunsFull() {
        RatioLease lease = new RatioLease();
        assertEquals(1.0f, lease.held());
        assertEquals(1.0f, lease.tick());
    }

    @Test
    void aGrantedRatioHoldsForExactlyItsTicks() {
        RatioLease lease = new RatioLease();
        lease.grant(0.125f, 3);
        assertEquals(0.125f, lease.held());
        assertEquals(0.125f, lease.tick());
        assertEquals(0.125f, lease.tick());
        assertEquals(1.0f, lease.tick());
        assertEquals(1.0f, lease.tick());
    }

    @Test
    void renewingBeforeItLapsKeepsTheRatioForAFreshLease() {
        RatioLease lease = new RatioLease();
        lease.grant(0.25f, 4);
        lease.tick();
        lease.tick();
        lease.grant(0.25f, 4);
        for (int i = 0; i < 3; i++) {
            assertEquals(0.25f, lease.tick());
        }
        assertEquals(1.0f, lease.tick());
    }

    @Test
    void aHelmThatStoppedRenewingLetsTheRatioGoBackToFullAndItStaysThere() {
        RatioLease lease = new RatioLease();
        lease.grant(0.5f, 2);
        lease.tick();
        lease.tick();
        for (int i = 0; i < 100; i++) {
            assertEquals(1.0f, lease.tick());
        }
    }

    @Test
    void aNewRatioReplacesTheOldOneAtOnce() {
        RatioLease lease = new RatioLease();
        lease.grant(0.125f, 10);
        lease.grant(0.5f, 10);
        assertEquals(0.5f, lease.held());
    }

    @Test
    void aReloadedSealKeepsItsSavedRatioThroughTheGraceAndThenLetsItGo() {
        RatioLease lease = new RatioLease();
        lease.grant(0.125f, 40);
        for (int i = 0; i < 39; i++) {
            assertEquals(0.125f, lease.tick());
        }
        assertEquals(1.0f, lease.tick());
    }
}
