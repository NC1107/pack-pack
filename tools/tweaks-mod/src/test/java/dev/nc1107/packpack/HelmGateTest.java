package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import java.io.IOException;
import java.io.Reader;
import java.nio.charset.StandardCharsets;
import java.util.List;
import org.junit.jupiter.api.Test;

class HelmGateTest {

    @Test
    void everyFailedCheckIsNamedInTheOrderTheyAreChecked() {
        List<HelmGate.Gap> gaps = HelmGate.gaps(List.of(
                new RelicHelm.Result("no_power"),
                new RelicHelm.Result("thruster_not_seated"),
                new RelicHelm.Result("screw_incomplete", "1/9")));
        assertEquals(List.of(
                "message.packpack_tweaks.helm.gap.battery",
                "message.packpack_tweaks.helm.gap.seated",
                "message.packpack_tweaks.helm.gap.screw"), gaps.stream().map(HelmGate.Gap::key).toList());
        assertEquals(List.of("1/9"), gaps.get(2).args());
    }

    @Test
    void aFailureThatNamesNoPartAddsNoGap() {
        assertTrue(HelmGate.gaps(List.of(new RelicHelm.Result("not_aboard"))).isEmpty());
        assertTrue(HelmGate.gaps(List.of()).isEmpty());
    }

    @Test
    void everyPhraseAndTooltipLineIsInTheLangFile() throws IOException {
        JsonObject lang = lang();
        for (String key : List.of("no_power", "no_thruster", "thruster_not_seated", "screw_incomplete", "door_open", "flooded")) {
            String phrase = HelmGate.gaps(List.of(new RelicHelm.Result(key, "1/9"))).get(0).key();
            assertTrue(lang.has(phrase), phrase);
        }
        assertTrue(lang.has("message.packpack_tweaks.helm.missing"));
        for (String line : DriveTooltip.THRUSTER_LINES) {
            assertTrue(lang.has(line), line);
        }
        for (String line : DriveTooltip.HELM_LINES) {
            assertTrue(lang.has(line), line);
        }
        for (String key : List.of("door_open", "door.top_hatch", "door.at")) {
            assertTrue(lang.has("message.packpack_tweaks.helm." + key), key);
        }
    }

    private static JsonObject lang() throws IOException {
        try (Reader reader = new java.io.InputStreamReader(
                HelmGateTest.class.getResourceAsStream("/assets/packpack_tweaks/lang/en_us.json"), StandardCharsets.UTF_8)) {
            return JsonParser.parseReader(reader).getAsJsonObject();
        }
    }
}
