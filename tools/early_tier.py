"""What chapter 1 must not find lying around: metals, metal gear, diamonds and GregTech's tiers.

Chapter 1 is built so the first iron comes from the wrecks near spawn and the sifter. Ruins, shipwrecks and
buried treasure that hand out ingots or gear would be an easy way around it, so build_worldgen.py rewrites
their loot tables and check_worldgen.py fails when one of these items can still come out of a table the world
uses, or when ore is generated at all.
"""

from __future__ import annotations

import re

METALS = ("iron", "gold", "copper", "netherite")
GEAR = ("sword", "axe", "pickaxe", "shovel", "hoe", "helmet", "chestplate", "leggings", "boots", "horse_armor")

_EARLY_TIER = re.compile(
    r"^(?:"
    rf"minecraft:(?:iron|golden|diamond|netherite|chainmail)_(?:{'|'.join(GEAR)})"
    rf"|minecraft:(?:{'|'.join(METALS)})_(?:ingot|nugget|block)"
    r"|minecraft:raw_(?:iron|gold|copper)(?:_block)?"
    r"|minecraft:(?:diamond|diamond_block|netherite_scrap|ancient_debris|netherite_upgrade_smithing_template"
    r"|trident|tnt|ender_eye)"
    r"|minecraft:(?:deepslate_)?(?:copper|emerald|coal)_ore|minecraft:(?:emerald|coal)_block"
    r"|minecraft:(?:waxed_)?(?:(?:exposed|weathered|oxidized)_)?(?:cut_)?copper(?:_block)?"
    r"|minecraft:(?:obsidian|crying_obsidian)"
    r"|minecraft:(?:(?:water|lava|powder_snow|milk)_)?bucket|minecraft:(?:flint_and_steel|shears|clock)"
    r"|minecraft:(?:iron_door|iron_trapdoor|iron_bars|chain|hopper|cauldron|(?:chipped_|damaged_)?anvil|minecart)"
    r"|minecraft:(?:powered_|detector_|activator_)?rail"
    r"|gtceu:.+"
    r")$"
)

# Gold in the name, but food: not a way past chapter 1.
FOOD = {"minecraft:golden_apple", "minecraft:enchanted_golden_apple", "minecraft:golden_carrot"}

# Blocks of ore, as the world generation places them: vanilla and mod ores, and Create's striated rock,
# which only comes with its ore veins.
_ORE = re.compile(r"(?:^|[:_])ore(?:_|$)|_ore$|^create:(?:asurine|crimsite|ochrum|veridium)$|ancient_debris")


def is_early_tier(item: str) -> bool:
    return item not in FOOD and _EARLY_TIER.match(item) is not None


def is_ore_block(block: str) -> bool:
    return _ORE.search(block) is not None


# Loot tables the Council sells by the bag: they give out GregTech items on purpose, each tier's own and nothing of a
# higher one, to a player who has proven the tier (tests/test_council.py). No container or fishing line reaches them, so
# the scan of the world still finds nothing early tier lying around.
SUPPLY_BAG_TABLES = {
    "packpack_tweaks:bags/steam": "bought with coins at a terminal by a player who holds a steel ingot",
    "packpack_tweaks:bags/lv": "bought with coins at a terminal by a player who holds an LV machine hull",
    "packpack_tweaks:bags/mv": "bought with coins at a terminal by a player who holds an MV machine hull",
}
