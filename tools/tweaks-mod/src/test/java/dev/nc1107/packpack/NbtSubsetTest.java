package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.google.gson.JsonObject;
import java.util.List;
import net.minecraft.nbt.CompoundTag;
import org.junit.jupiter.api.Test;

class NbtSubsetTest {

    @Test
    void keepsOnlyTheNamedFieldsThatExist() {
        CompoundTag tag = new CompoundTag();
        tag.putInt("Depth", 190);
        tag.putInt("Dock", 3);
        tag.putFloat("Speed", 64f);
        tag.putString("id", "create_submarine:command_sub");
        JsonObject json = NbtSubset.of(tag, List.of("Depth", "Fill", "Speed"));
        assertEquals(190, json.get("Depth").getAsInt());
        assertEquals(64.0, json.get("Speed").getAsDouble());
        assertFalse(json.has("Fill"));
        assertFalse(json.has("Dock"));
        assertFalse(json.has("id"));
    }

    @Test
    void nestedCompoundsAndNumbersConvert() {
        CompoundTag governor = new CompoundTag();
        governor.putString("reason", "rising_ground");
        governor.putBoolean("braking", true);
        CompoundTag tag = new CompoundTag();
        tag.put("Governor", governor);
        JsonObject json = NbtSubset.of(tag, List.of("Governor"));
        assertEquals("rising_ground", json.getAsJsonObject("Governor").get("reason").getAsString());
        assertEquals(1, json.getAsJsonObject("Governor").get("braking").getAsInt());
    }

    @Test
    void theDepthComputerAndTheHelmAreNamed() {
        assertTrue(NbtSubset.NAMED.get("create_submarine:command_sub").containsAll(List.of("TargetDepth", "AutoTarget", "Fill", "Pumps", "Status")));
        assertTrue(NbtSubset.NAMED.containsKey("packpack_tweaks:relic_helm"));
        assertEquals(List.of("Speed", "Network"), NbtSubset.KINETIC);
        assertEquals(NbtSubset.KINETIC, NbtSubset.NAMED.get("create_submarine:pump_controller"), "the ballast pump's speed is named on purpose");
    }

    @Test
    void theTelegraphTheTypewriterAndTheLinksAreNamedToo() {
        assertTrue(NbtSubset.NAMED.get("create:redstone_link").containsAll(List.of("FrequencyFirst", "FrequencyLast", "Transmit", "Receive")));
        assertEquals(List.of("Keys"), NbtSubset.NAMED.get("simulated:linked_typewriter"));
        assertEquals(List.of("Powered"), NbtSubset.LEVER);
    }
}
