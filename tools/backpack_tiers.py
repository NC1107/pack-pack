"""Sophisticated Backpacks' recipes, put on the pack's tiers instead of the mod's metal ladder.

The mod makes every backpack and upgrade out of iron, gold, diamonds and ender pearls, which the sea gives long before
the steam age. Here the backpack sizes follow the machine tiers: the basic and copper backpacks stay early, iron needs
steam age steel plates, gold needs an LV electric motor and diamond an LV robot arm (chapter 1 ends at LV, so the diamond backpack
stays makeable in it); the upgrades that ask for more follow with an MV part. Stack upgrades and the
other upgrades follow the same ladder, and the upgrades that asked for an ender pearl take ocean or GregTech goods
instead. Netherite, Nether star, ghast tear, End crystal and ender eye recipes are left as the mod wrote them.

The new files are datapack overrides in pack/kubejs/data/sophisticatedbackpacks/recipe. They keep the mod's own recipe
types (`backpack_upgrade`, `upgrade_next_tier`), because those carry the backpack's or upgrade's contents and settings
over to the result.

    python3 tools/backpack_tiers.py            check the committed files against the mod's jar
    python3 tools/backpack_tiers.py --update   rewrite them
"""

from __future__ import annotations

import argparse
import copy
import json
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import boot_server  # noqa: E402

OUT = ROOT / "pack/kubejs/data/sophisticatedbackpacks/recipe"
MOD = "sophisticatedbackpacks"
RECIPES = f"data/{MOD}/recipe/"

STEEL = {"item": "gtceu:steel_plate"}
LV_PART = {"item": "gtceu:lv_electric_motor"}
MV_PART = {"item": "gtceu:mv_electric_motor"}
LV_ARM = {"item": "gtceu:lv_robot_arm"}
PART_KEY = "Q"
IRON = {"tag": "c:ingots/iron"}

# Recipes whose iron becomes steel plates: the upgrades that need a furnace, a piston or a table in them.
STEEL_UPGRADES = (
    "compacting_upgrade", "crafting_upgrade", "deposit_upgrade", "restock_upgrade", "jukebox_upgrade", "stonecutter_upgrade",
    "smithing_upgrade", "smelting_upgrade", "blasting_upgrade", "smoking_upgrade", "tool_swapper_upgrade", "anvil_upgrade",
    "blasting_upgrade_from_smelting_upgrade", "auto_blasting_upgrade_from_auto_smelting_upgrade",
    "magnet_upgrade", "advanced_magnet_upgrade", "refill_upgrade", "mob_catcher_upgrade",
)
# Upgrades that also take a part: an LV electric motor for the gold ones, an MV one for the diamond ones.
LV_UPGRADES = ("advanced_filter_upgrade", "battery_upgrade")
MV_UPGRADES = (
    "advanced_compacting_upgrade", "advanced_deposit_upgrade", "advanced_feeding_upgrade", "advanced_jukebox_upgrade",
    "advanced_magnet_upgrade_from_basic", "advanced_pickup_upgrade", "advanced_pump_upgrade", "advanced_refill_upgrade",
    "advanced_restock_upgrade", "advanced_tool_swapper_upgrade", "advanced_void_upgrade", "auto_blasting_upgrade",
    "auto_smelting_upgrade", "auto_smoking_upgrade", "anvil_upgrade",
)
# What stands in for the ender pearl, by recipe: the key to replace, and what goes there.
PEARL = "E"
PEARL_SUBSTITUTES = {
    "magnet_upgrade": {"item": "gtceu:magnetic_steel_rod"},
    "advanced_magnet_upgrade": {"item": "gtceu:magnetic_steel_rod"},
    "feeding_upgrade": {"item": "minecraft:dried_kelp_block"},
    "void_upgrade": {"item": "minecraft:ink_sac"},
    "refill_upgrade": {"item": "minecraft:slime_ball"},
    "mob_catcher_upgrade": {"item": "minecraft:slime_ball"},
}
# Stack upgrades: the rings of iron blocks become steel plates, and each gold or diamond ring gives up one block for a part.
STACK_STEEL = (
    "stack_upgrade_tier_1", "stack_upgrade_tier_1_from_starter", "stack_upgrade_starter_tier_to_tier_1_conversion",
)
STACK_LV = ("stack_upgrade_tier_2", "stack_upgrade_tier_1_to_tier_2_conversion", "stack_upgrade_starter_tier_to_tier_2_conversion")
STACK_MV = (
    "stack_upgrade_tier_3", "stack_upgrade_tier_2_to_tier_3_conversion", "stack_upgrade_tier_1_to_tier_3_conversion",
    "stack_upgrade_starter_tier_to_tier_3_conversion",
)
BACKPACKS = {
    "iron_backpack": (["SSS", "SBS", "SSS"], {"B": {"item": f"{MOD}:backpack"}, "S": STEEL}),
    "iron_backpack_from_copper": ([" S ", "SBS", " S "], {"B": {"item": f"{MOD}:copper_backpack"}, "S": STEEL}),
    "gold_backpack": (["GQG", "GBG", "GGG"], {"B": {"item": f"{MOD}:iron_backpack"}, "G": {"tag": "c:ingots/gold"}, PART_KEY: LV_PART}),
    "diamond_backpack": (["DQD", "DBD", "DDD"], {"B": {"item": f"{MOD}:gold_backpack"}, "D": {"tag": "c:gems/diamond"}, PART_KEY: LV_ARM}),
}
CHANGED = sorted({*BACKPACKS, *STEEL_UPGRADES, *LV_UPGRADES, *MV_UPGRADES, *PEARL_SUBSTITUTES, *STACK_STEEL, *STACK_LV, *STACK_MV})
FILLERS = ("c:dusts/redstone", "c:storage_blocks/redstone")


def free_cell(pattern: list[str], key: dict) -> tuple[int, int]:
    """Where a part goes: the first empty cell, else the last cell of redstone."""
    for row, line in enumerate(pattern):
        if " " in line:
            return row, line.index(" ")
    for row in range(len(pattern) - 1, -1, -1):
        for column in range(len(pattern[row]) - 1, -1, -1):
            if key.get(pattern[row][column], {}).get("tag") in FILLERS:
                return row, column
    raise ValueError(f"no room for a part in {pattern}")


def put(pattern: list[str], row: int, column: int, letter: str) -> list[str]:
    out = list(pattern)
    out[row] = out[row][:column] + letter + out[row][column + 1:]
    return out


def with_part(recipe: dict, part: dict) -> None:
    row, column = free_cell(recipe["pattern"], recipe["key"])
    recipe["pattern"] = put(recipe["pattern"], row, column, PART_KEY)
    recipe["key"][PART_KEY] = part


def with_part_row(recipe: dict, part: dict) -> None:
    """A two row pattern gets a third row for the part, so the upgrade it grows from keeps its place."""
    width = len(recipe["pattern"][0])
    recipe["pattern"] = [*recipe["pattern"], " " * (width // 2) + PART_KEY + " " * (width - width // 2 - 1)]
    recipe["key"][PART_KEY] = part


def swap_ring_corner(recipe: dict, part: dict) -> None:
    """One block of a ring of 8 gives way to the part, at the top middle."""
    recipe["pattern"] = put(recipe["pattern"], 0, 1, PART_KEY)
    recipe["key"][PART_KEY] = part


def steel_for_iron(recipe: dict) -> None:
    for letter, ingredient in recipe["key"].items():
        if ingredient.get("tag") in ("c:ingots/iron", "c:storage_blocks/iron"):
            recipe["key"][letter] = copy.deepcopy(STEEL)


def transform(name: str, original: dict) -> dict:
    recipe = copy.deepcopy(original)
    if name in BACKPACKS:
        recipe["pattern"], recipe["key"] = copy.deepcopy(BACKPACKS[name][0]), copy.deepcopy(BACKPACKS[name][1])
        return recipe
    if name in STEEL_UPGRADES or name in STACK_STEEL:
        steel_for_iron(recipe)
    if name in PEARL_SUBSTITUTES:
        recipe["key"][PEARL] = copy.deepcopy(PEARL_SUBSTITUTES[name])
    if name in LV_UPGRADES:
        (with_part_row if len(recipe["pattern"]) < 3 else with_part)(recipe, copy.deepcopy(LV_PART))
    if name in MV_UPGRADES:
        with_part(recipe, copy.deepcopy(MV_PART))
    if name in STACK_LV:
        swap_ring_corner(recipe, copy.deepcopy(LV_PART))
    if name in STACK_MV:
        swap_ring_corner(recipe, copy.deepcopy(MV_PART))
    used = {cell for row in recipe["pattern"] for cell in row}
    recipe["key"] = {letter: ingredient for letter, ingredient in recipe["key"].items() if letter in used}
    return recipe


def mod_jar(server: Path = boot_server.SERVER) -> Path:
    return next(iter(sorted((server / "mods").glob("sophisticatedbackpacks-*.jar"))))


def originals(jar: Path) -> dict[str, dict]:
    with zipfile.ZipFile(jar) as z:
        return {name: json.loads(z.read(RECIPES + name + ".json")) for name in CHANGED}


def render(recipe: dict) -> str:
    return json.dumps(recipe, indent=2, ensure_ascii=False) + "\n"


def expected(jar: Path) -> dict[str, str]:
    return {name: render(transform(name, original)) for name, original in originals(jar).items()}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--update", action="store_true")
    parser.add_argument("--jar", type=Path, default=None, help="the mod's jar (default: the one in run/server/mods)")
    args = parser.parse_args()
    want = expected(args.jar or mod_jar())
    if args.update:
        OUT.mkdir(parents=True, exist_ok=True)
        for name, text in want.items():
            (OUT / f"{name}.json").write_text(text, encoding="utf-8")
        print(f"wrote {len(want)} recipes to {OUT}")
        return 0
    stale = [name for name, text in want.items() if not (OUT / f"{name}.json").is_file()
             or (OUT / f"{name}.json").read_text(encoding="utf-8") != text]
    for name in stale:
        print(f"STALE {name}")
    return 1 if stale else 0


if __name__ == "__main__":
    sys.exit(main())
