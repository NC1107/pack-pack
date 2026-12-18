"""Where a chapter 1 player's items come from besides recipes: what the world hands over, and what they may dig."""

from __future__ import annotations

from collections import Counter

import build_worldgen
import start_sub
import wrecks

START, WRECK, DOME = "start", "wreck", "dome"

# What a player digs from the floor near the start sub with their hands. The ch1.recipe_closure scenario reads the
# fresh world's region files and fails when the floor near spawn holds none of these, so this list is a measured one.
# Sand lies under a gravel cover in cold oceans, so it takes a short dig, and kelp stands on every floor; clay is left
# out because the survey sub and the sifter give it and the closure does not need a patch to be near.
DIG = ("minecraft:sand", "minecraft:gravel", "minecraft:kelp")
# What the kit's harpoon gun drags in from the schools around the sub, and what the fish trap's table rolls most.
CATCH = ("minecraft:cod", "minecraft:salmon")


def bare(item: str) -> str:
    """The registry id of an item written with components: `create:copper_backtank[create:banktank_air=600]`."""
    return item.split("[", 1)[0]


def start_stock() -> Counter[str]:
    """What a player is handed on the first join, and the start sub's chest, barrel and furnace."""
    stock: Counter[str] = Counter(bare(item) for item in start_sub.STARTER_KIT)
    for items in start_sub.container_contents().values():
        for _, item, count in items:
            stock[bare(item)] += count
    return stock


# A sea lantern drops 2 to 3 prismarine crystals, and every wreck has one burning beside its barrel.
LANTERN_CRYSTALS = 2


def wreck_stock() -> Counter[str]:
    """Every wreck's barrel, the drive that sits in the courier's stern and mines out as an item, and the crystals
    of the lantern each hull carries."""
    stock: Counter[str] = Counter()
    for wreck in wrecks.WRECKS:
        for item, count in wreck.loot:
            stock[item] += count
        if wreck.stern:
            stock[bare(wreck.stern)] += 1
        stock["minecraft:prismarine_crystals"] += LANTERN_CRYSTALS
    return stock


def dome_stock() -> Counter[str]:
    """The cache in every dome's airlock tube, reachable once the keycard has opened the first one."""
    return Counter({item: count for item, count in build_worldgen.DOME_CACHE})


def stock(*phases: str) -> Counter[str]:
    parts = {START: start_stock, WRECK: wreck_stock, DOME: dome_stock}
    total: Counter[str] = Counter()
    for phase in phases:
        total += parts[phase]()
    return total
