package dev.nc1107.packpack;

import java.util.ArrayList;
import java.util.List;
import java.util.Map;

/**
 * What the helm tells a player who uses it before the launch: every part still missing, not only the first the
 * launch stopped at, so someone who has seated the thruster still sees that the screw has one blade.
 */
final class HelmGate {
    /** A launch failure that names a part to fix, by the key of its message, and the lang key of the short phrase for it. */
    private static final Map<String, String> PHRASES = Map.of(
            "no_power", "message.packpack_tweaks.helm.gap.battery",
            "no_thruster", "message.packpack_tweaks.helm.gap.thruster",
            "thruster_not_seated", "message.packpack_tweaks.helm.gap.seated",
            "screw_incomplete", "message.packpack_tweaks.helm.gap.screw",
            "door_open", "message.packpack_tweaks.helm.gap.door",
            "flooded", "message.packpack_tweaks.helm.gap.flooded",
            "hull_unrated", "message.packpack_tweaks.helm.gap.unrated");

    /** One missing part: the lang key of its phrase and the arguments of that phrase. */
    record Gap(String key, List<Object> args) {
    }

    private HelmGate() {
    }

    /** The parts missing, in the order the checks report them, from the failure of each check that failed. */
    static List<Gap> gaps(List<RelicHelm.Result> failures) {
        List<Gap> gaps = new ArrayList<>();
        for (RelicHelm.Result failure : failures) {
            String phrase = PHRASES.get(failure.key());
            if (phrase != null) {
                gaps.add(new Gap(phrase, List.of(failure.args())));
            }
        }
        return gaps;
    }
}
