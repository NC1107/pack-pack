package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.google.gson.JsonObject;
import java.util.List;
import java.util.UUID;
import net.minecraft.core.BlockPos;
import org.junit.jupiter.api.Test;

class ContactJsonTest {
    private static final UUID SHIP = UUID.fromString("00000000-0000-0000-0000-000000000001");

    private static ContactLog.Contact propellerOnStone() {
        return new ContactLog.Contact(1500, SHIP, 3.0, -41.5, -8.0, 0.5, true, new BlockPos(2, 5, 7),
                "create_submarine:submarine_propeller", new BlockPos(-42, -8, 0), "minecraft:stone");
    }

    @Test
    void aContactNamesTheShipBlockAndTheWorldBlockItMet() {
        JsonObject first = ShipJson.contacts(new ShipJson.Contacts(2, 4, 2, List.of(propellerOnStone()), propellerOnStone()))
                .getAsJsonObject("first");
        assertEquals(1500, first.get("tick").getAsLong());
        assertEquals("create_submarine:submarine_propeller", first.get("block").getAsString());
        assertEquals(3, first.getAsJsonArray("cell").size());
        assertEquals(2, first.getAsJsonArray("cell").get(0).getAsInt());
        assertEquals("minecraft:stone", first.get("world_block").getAsString());
        assertEquals(-42, first.getAsJsonArray("world").get(0).getAsInt());
    }

    @Test
    void theFirstContactIsLeftOutWhileThereIsNone() {
        JsonObject contacts = ShipJson.contacts(new ShipJson.Contacts(0, 0, 0, List.of()));
        assertFalse(contacts.has("first"));
        assertTrue(contacts.getAsJsonArray("last").isEmpty());
    }

    @Test
    void aContactWithoutBlocksStillReportsWhereItWas() {
        JsonObject last = ShipJson.contacts(new ShipJson.Contacts(1, 1, 1,
                List.of(new ContactLog.Contact(9, SHIP, 1.0, 1.0, 2.0, 3.0, false)))).getAsJsonArray("last").get(0).getAsJsonObject();
        assertFalse(last.has("block"));
        assertFalse(last.has("world"));
        assertFalse(last.get("terrain").getAsBoolean());
    }
}
