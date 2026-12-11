package dev.nc1107.packpack;

import java.util.List;

/** The lang keys of the relic thruster's and the relic helm's tooltips, one line each, so a test can hold them to the lang file. */
final class DriveTooltip {
    static final List<String> THRUSTER_LINES = List.of(
            "item.packpack_tweaks.relic_thruster.tooltip.drive",
            "item.packpack_tweaks.relic_thruster.tooltip.power",
            "item.packpack_tweaks.relic_thruster.tooltip.seat");
    static final List<String> HELM_LINES = List.of(
            "item.packpack_tweaks.relic_helm.tooltip.check",
            "item.packpack_tweaks.relic_helm.tooltip.parts",
            "item.packpack_tweaks.relic_helm.tooltip.doors");
    static final List<String> WHEEL_LINES = List.of(
            "item.packpack_tweaks.ship_wheel.tooltip.use",
            "item.packpack_tweaks.ship_wheel.tooltip.leave");

    private DriveTooltip() {
    }
}
