package dev.nc1107.packpack;

import java.util.List;

final class TabOrder {
    /** The hull first, then the engine bay and bridge in the order the sub is brought back to life, then the dome's. */
    static final List<String> ITEMS = List.of(
            "relic_hull", "relic_glass", "relic_door", "relic_hatch", "relic_shaft_seal",
            "propeller_mark", "relic_thruster", "relic_helm", "ship_wheel",
            "relic_battery", "relic_computer", "relic_power_cell", "council_keycard", "pp_coin", "council_plate", "sonar_module", "supply_bag_steam", "supply_bag_lv", "supply_bag_mv", "diving_lamp", "harpoon_gun", "fish_trap", "fish_oil", "hull_searchlight", "cargo_winch",
            "black_box",
            "dome_glass", "dome_hull", "dome_airlock", "council_terminal", "sea_sediment", "rich_sea_sediment", "vent_core", "vent_nozzle", "sulfur_crust");

    private TabOrder() {
    }
}
