"""The steam age against the real recipes: from the dome's arrival to the first boiler, steel and rubber.

GregTech's steam machines need bronze, which needs tin, and the sea floor has no ore, so this asks the same question
chapter 1's closure does about the recipes the live server holds (`/packpack recipes dump`, which writes GregTech's
machine recipes with their items too): what can a player make, and what does it cost.

`python3 tools/chapter1/steam.py [recipes.json]` prints every finding of a dump (default: the committed snapshot).
"""

from __future__ import annotations

import math
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

from chapter1 import analysis, closure, sources  # noqa: E402
from chapter1 import recipes as rc  # noqa: E402

SNAPSHOT = ROOT / "tests/fixtures/steam_age_recipes.json"
BOILER = "gtceu:lp_steam_solid_boiler"
# A steam machine works once its block is made and a boiler stands beside it; the coke oven and the primitive blast
# furnace are multiblocks that need no steam.
STEAM_MACHINES: dict[str, tuple[closure.Alternatives, ...]] = {
    "gtceu:forge_hammer": (("gtceu:lp_steam_forge_hammer",), (BOILER,)),
    "gtceu:macerator": (("gtceu:lp_steam_macerator",), (BOILER,)),
    "gtceu:extractor": (("gtceu:lp_steam_extractor",), (BOILER,)),
    "gtceu:alloy_smelter": (("gtceu:lp_steam_alloy_smelter",), (BOILER,)),
    "gtceu:compressor": (("gtceu:lp_steam_compressor",), (BOILER,)),
    "gtceu:coke_oven": (("gtceu:coke_oven",),),
    "gtceu:primitive_blast_furnace": (("gtceu:primitive_blast_furnace",),),
}
STEAM_TYPES = tuple(kind for kind, groups in STEAM_MACHINES.items() if any(BOILER in group for group in groups))
MACHINES = {**closure.MACHINES, **STEAM_MACHINES}
# Breaking the stone a smelted sediment makes gives cobblestone, which the closure has no way to dig.
DIG = (*sources.DIG, "minecraft:cobblestone")

TIN_DUST = "gtceu:tin_dust"
TINY_TIN_DUST = "gtceu:tiny_tin_dust"
SEDIMENT = "packpack_tweaks:sea_sediment"
HAMMER = "packpack:forge_hammer/hammer_sea_sediment"
SIFT = analysis.SIFT
CHARCOAL = "minecraft:charcoal"
COKE = "gtceu:coke_gem"
STEEL = "gtceu:steel_ingot"
BRONZE = "gtceu:bronze_ingot"
RESIN = "gtceu:sticky_resin"
RUBBER = "gtceu:rubber_ingot"
KIT = {BOILER: 1, "gtceu:lp_steam_forge_hammer": 1, "gtceu:lp_steam_extractor": 1, "gtceu:lp_steam_alloy_smelter": 1,
       "gtceu:lp_steam_compressor": 1, "gtceu:lp_steam_furnace": 1}
# What the steam age is for: everything the first steam kit makes, and the three things its machines then make.
# The quest book's line to the first LV machine: the kelp harvest and drying, the hull, and then the generator and the
# machine, whose circuits need wood plates, which only the steam macerator (a vent diamond) makes.
LV_LINE = ("create:mechanical_harvester", "create:encased_fan", "minecraft:campfire", "minecraft:dried_kelp_block", "gtceu:lv_machine_hull")
LV_VENT_LINE = ("gtceu:lv_steam_turbine", "gtceu:lv_electric_furnace")
COUNCIL_PLATE = "packpack_tweaks:council_plate"
TARGETS = (*KIT, "gtceu:coke_oven", "gtceu:primitive_blast_furnace", BRONZE, STEEL, COKE, RUBBER, *LV_LINE)
# Out of reach until the vents: the steam macerator takes two diamonds, which only a vent field gives.
GAP_TYPES = ("gtceu:macerator",)
# What a vent field's ore blocks drop (GregTech's basalt ore variants, tweaks mod VentLayout.Ore), the only ore in the world.
VENT_ORES = ("gtceu:raw_cassiterite", "gtceu:raw_galena", "gtceu:raw_sphalerite", "gtceu:raw_pyrite", "gtceu:raw_garnierite", "gtceu:raw_diamond")
STEAM_MACERATOR = "gtceu:lp_steam_macerator"
LEAD, DIAMOND = "gtceu:lead_ingot", "minecraft:diamond"
LINED_HELMET = "packpack:steel_lined_helmet"
# What the vents add on top of the steam age: the machines that need diamonds, lead, and tin that no sediment paid for.
VENT_TARGETS = (STEAM_MACERATOR, LEAD, DIAMOND, TIN_DUST, "create:copper_diving_helmet", *LV_VENT_LINE)
# The chapter's own recipes without which each raw need has no source: ids are matched by prefix.
SEA_SOURCES = {
    "tin": ("packpack:forge_hammer/", "packpack:macerator/"),
    "carbon": ("packpack:charcoal_from_kelp", "packpack:coke_oven/"),
    "resin": ("packpack:extractor/kelp_resin",),
}


@dataclass(frozen=True)
class Finding:
    name: str
    ok: bool
    detail: str = ""


class SteamAge:
    def __init__(self, entries: list[dict]):
        self.entries = entries
        self.recipes = analysis.chapter1_recipes(rc.parse_all(entries))
        self.stock = dict(sources.stock(*analysis.PHASES))
        self.closure = closure.reachable(self.recipes, self.stock, DIG, machines=MACHINES)
        self.costs = closure.price(self.closure, self.stock, DIG)
        self.by_hand_closure = closure.reachable(self.recipes, self.stock, DIG, STEAM_TYPES, MACHINES)
        self.by_hand_costs = closure.price(self.by_hand_closure, self.stock, DIG)
        self.vent_closure = closure.reachable(self.recipes, self.stock, (*DIG, *VENT_ORES), machines=MACHINES)

    def plan(self, targets: dict[str, int]) -> closure.Plan:
        """The cheapest runs for `targets` with every steam machine working."""
        return closure.solve(self.recipes, targets, self.stock, DIG, self.closure, self.costs)

    def by_hand(self, targets: dict[str, int]) -> closure.Plan:
        """The runs for `targets` before the first boiler: no steam machine works yet."""
        return closure.solve(self.recipes, targets, self.stock, DIG, self.by_hand_closure, self.by_hand_costs)

    def without(self, prefixes: tuple[str, ...], grains: bool = False, digs: tuple[str, ...] = DIG) -> closure.Closure:
        """What can be made when the recipes whose id starts with one of `prefixes` do not exist, and with the sifter's
        grains of tin left out when `grains` is set: the steam age as GregTech alone would have it."""
        kept = []
        for recipe in self.recipes:
            if recipe.id.startswith(prefixes):
                continue
            if grains and recipe.type == analysis.SIFTING:
                recipe = rc.Recipe(recipe.id, recipe.type, recipe.slots, tuple(r for r in recipe.results if r.item != TINY_TIN_DUST))
            kept.append(recipe)
        return closure.reachable(kept, self.stock, digs, machines=MACHINES)

    def first_boiler_sifts(self) -> int:
        return math.ceil(self.by_hand({BOILER: 1}).runs.get(SIFT, 0))

    def kit_sediment_hammered(self) -> int:
        return math.ceil(self.plan(KIT).runs.get(HAMMER, 0))

    def relevant(self) -> list[dict]:
        """The dump entries the steam age depends on: every runnable recipe of a target, of what that is made from, and
        so on down to the stock and the digs, before the vents and with their ore."""
        machines = {item for groups in MACHINES.values() for group in groups for item in group}
        ids: set[str] = set()
        for reached, targets in ((self.closure, (*TARGETS, *machines, TINY_TIN_DUST)), (self.vent_closure, (*TARGETS, *machines, *VENT_TARGETS))):
            producers: dict[str, list[rc.Recipe]] = {}
            for recipe in reached.usable:
                for item in recipe.outputs():
                    producers.setdefault(item, []).append(recipe)
            todo = [i for i in set(targets) if reached.can_make(i)]
            seen = set(todo)
            while todo:
                for recipe in producers.get(todo.pop(), ()):
                    if recipe.id in ids:
                        continue
                    ids.add(recipe.id)
                    for slot in recipe.slots:
                        for item in slot.items:
                            if item in reached.items and item not in seen:
                                seen.add(item)
                                todo.append(item)
        ids.add(LINED_HELMET)
        return [e for e in self.entries if e["id"] in ids]

    def findings(self) -> list[Finding]:
        return [*self.reach(), *self.scarcity(), *self.costs_found(), *self.vents()]

    def reach(self) -> list[Finding]:
        missing = [item for item in TARGETS if not self.closure.can_make(item)]
        found = [Finding("every item of the first steam kit, coke, steel and rubber, and the line up to the LV hull, can be made", not missing,
                         ", ".join(missing) or f"{len(TARGETS)} items")]
        kinds = [kind for kind in STEAM_MACHINES if kind not in self.closure.types and kind not in GAP_TYPES]
        found.append(Finding("every steam machine and multiblock the pack's recipes use works before the vents", not kinds,
                             ", ".join(kinds) or f"all but {', '.join(GAP_TYPES)}, which takes diamonds"))
        found.append(Finding("the first boiler needs no steam machine", not self.by_hand({BOILER: 1}).shortfall,
                             f"short of {dict(self.by_hand({BOILER: 1}).shortfall)}"))
        return found

    def scarcity(self) -> list[Finding]:
        """Each raw need has no source but the sea: take the pack's recipe away and it cannot be made."""
        found = []
        for need, prefixes, items in (("tin", SEA_SOURCES["tin"], (TIN_DUST, BRONZE, BOILER)),
                                      ("carbon", SEA_SOURCES["carbon"], (CHARCOAL, COKE, STEEL)),
                                      ("resin", SEA_SOURCES["resin"], (RESIN, RUBBER))):
            shut = self.without(prefixes, grains=need == "tin")
            gained = [item for item in items if shut.can_make(item)]
            found.append(Finding(f"without the sea's {need} none of {', '.join(items)} can be made", not gained,
                                 f"still made: {gained}" if gained else "all out of reach"))
        return found

    def vents(self) -> list[Finding]:
        """What the vent fields change: diamonds and lead exist only there, the steam macerator follows, tin no longer
        waits on the sediment, and the steel lining is made from what the steam age already gives."""
        digs = (*DIG, *VENT_ORES)
        missing = [item for item in (STEAM_MACERATOR, LEAD, DIAMOND) if not self.vent_closure.can_make(item)]
        before = [item for item in (STEAM_MACERATOR, LEAD, DIAMOND) if self.closure.can_make(item)]
        shut = self.without(SEA_SOURCES["tin"], grains=True, digs=digs)
        tin = [item for item in (TIN_DUST, BRONZE, BOILER) if not shut.can_make(item)]
        lining = next((r for r in self.recipes if r.id == LINED_HELMET), None)
        unmade = [i for slot in (lining.slots if lining else ()) for i in slot.items[:1] if i != COUNCIL_PLATE and not self.closure.can_make(i)]
        generator = [item for item in LV_VENT_LINE if self.closure.can_make(item) or not self.vent_closure.can_make(item)]
        return [Finding("with a vent field's ore the steam macerator, lead and diamonds can be made", not missing, ", ".join(missing) or "all three"),
                Finding("the first LV generator and machine can be made with the vents' diamonds and not without", not generator,
                        f"wrong either way: {generator}" if generator else "wood plates for the circuits wait for the steam macerator"),
                Finding("without the vents none of them can be", not before, f"already made: {before}" if before else "all out of reach"),
                Finding("with the vents bronze and the boiler need no sediment", not tin, f"still short: {tin}" if tin else "tin comes from cassiterite alone"),
                Finding("the steel lining takes only what the steam age makes and the Council's plate", lining is not None and not unmade,
                        f"not made: {unmade}" if lining else "no recipe " + LINED_HELMET)]

    def costs_found(self) -> list[Finding]:
        sifts, hammered = self.first_boiler_sifts(), self.kit_sediment_hammered()
        return [Finding("the first boiler is paid for in sifts", sifts > 0, f"{sifts} sifts of sea sediment for its tin"),
                Finding("the first steam kit is paid for in hammered sediment", hammered > 0,
                        f"{hammered} sediment crushed, {self.plan(KIT).chain(TIN_DUST)}")]


def main() -> int:
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else SNAPSHOT
    age = SteamAge(rc.read_entries(path))
    failed = 0
    for finding in age.findings():
        failed += not finding.ok
        print(f"{'ok  ' if finding.ok else 'FAIL'} {finding.name}" + (f"\n       {finding.detail}" if finding.detail else ""))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
