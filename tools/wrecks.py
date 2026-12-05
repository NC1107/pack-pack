"""Crushed sub wrecks near spawn, the salvage that starts chapter 1.

The dredge needs an encased fan, the fan needs a propeller, and the propeller needs iron plates,
which only the dredge makes: so the first iron, copper and redstone come from these wrecks.
The survey sub also holds the mechanical press, whose own recipe needs an iron block nobody can make.
The council courier's stern still holds a relic thruster, the drive that gets the saucer moving.
Each wreck is a real Deep Seas crush: tools/wreck_designs.py's intact sub, sunk past its hull ratings in a real world
and saved with a structure block once it lay on the floor (tools/wreck_templates/). The worldgen datapack places that
template the first time the wreck's chunk loads, like the start sub.
"""

from __future__ import annotations

import functools
from dataclasses import dataclass
from pathlib import Path

import nbt

Cell = tuple[int, int, int]

TEMPLATES = Path(__file__).resolve().parent / "wreck_templates"
BARREL_BLOCK = "minecraft:barrel"
HULL_SAMPLE = "minecraft:waxed_weathered_cut_copper"


@dataclass(frozen=True)
class Wreck:
    name: str
    title: str
    x: int
    z: int
    loot: tuple[tuple[str, int], ...]
    stern: str | None = None


WRECKS = (
    Wreck("supply_skiff", "Supply Skiff", 64, 24, (
        ("create:propeller", 2), ("minecraft:iron_nugget", 18), ("minecraft:copper_ingot", 6),
        ("minecraft:redstone", 12), ("create:andesite_alloy", 4),
    )),
    Wreck("survey_sub", "Survey Sub", 40, -110, (
        ("minecraft:iron_ingot", 9), ("create:mechanical_press", 1), ("create:shaft", 4), ("create:cogwheel", 2),
        ("minecraft:clay_ball", 8), ("minecraft:redstone", 8),
    )),
    Wreck("council_courier", "Council Courier", -120, 70, (
        ("create:andesite_encased_shaft", 2), ("minecraft:copper_ingot", 4), ("minecraft:iron_nugget", 9),
    ), stern="packpack_tweaks:relic_thruster[facing=east]"),
)


def loot_table(wreck: Wreck) -> dict:
    """Fixed salvage, one pool per stack, so every player (Lootr) finds the same parts."""
    return {"type": "minecraft:chest", "pools": [
        {"rolls": 1, "entries": [{"type": "minecraft:item", "name": item,
                                  "functions": [{"function": "minecraft:set_count", "count": count}]}]}
        for item, count in wreck.loot
    ]}


@dataclass(frozen=True)
class Template:
    """A wreck as its structure template holds it: the size, and the block state of every cell the template places."""
    size: Cell
    cells: dict[Cell, str]

    def find(self, block: str) -> list[Cell]:
        return sorted(cell for cell, state in self.cells.items() if state.split("[", 1)[0] == block)


def state_text(entry: dict) -> str:
    properties = ",".join(f"{key}={value}" for key, value in sorted(entry.get("Properties", {}).items()))
    return f"{entry['Name']}[{properties}]" if properties else entry["Name"]


@functools.cache
def template(wreck: Wreck) -> Template:
    root = nbt.read(TEMPLATES / f"{wreck.name}.nbt")
    palette = [state_text(entry) for entry in root["palette"]]
    cells = {tuple(block["pos"]): palette[block["state"]] for block in root["blocks"]}
    return Template(tuple(root["size"]), cells)


def blocks(wreck: Wreck) -> dict[Cell, str]:
    """Every cell the template places: the crushed hull, the water it floods, the barrel, the light and the stern."""
    return dict(template(wreck).cells)


def size(wreck: Wreck) -> Cell:
    return template(wreck).size


def barrel_cell(wreck: Wreck) -> Cell:
    (cell,) = template(wreck).find(BARREL_BLOCK)
    return cell


def template_id(wreck: Wreck) -> str:
    return f"packpack:wreck_{wreck.name}"


def build_function(wreck: Wreck) -> list[str]:
    """Commands relative to the first water block above the sea floor under the wreck: the template's own corner is one
    block below it, so the bottom row of the wreck lies in the floor."""
    length, height, width = size(wreck)
    return [f"fill ~-1 ~ ~-1 ~{length} ~{height} ~{width} minecraft:water",
            f"place template {template_id(wreck)} ~ ~-1 ~"]


# What a wreck settles through to reach the floor. The ocean floor heightmap doesn't see Lost Worlds' sea floor (it put
# the wrecks on the surface). Everything without a collision shape is passed (water, every mod's plants and corals), the
# same rule as the terrain probe, from the committed soft list. The sea pickle is hard to a hull but small enough that a
# wreck built over it is the better picture than one standing on it.
EXTRA_SINKS = ("minecraft:sea_pickle",)
SINKS_TAG = "packpack:wreck_sinks"


def sinks() -> list[str]:
    """The block ids the settling walk passes through, sorted."""
    from e2e import terrain
    return sorted({*terrain.soft_blocks(), *EXTRA_SINKS})
# Well above any sea floor hill near spawn (the floor is around y -14).
SEARCH_FROM_Y = 40
# The settling stops here at the latest, so a column without a floor ends the recursion instead of
# walking down to the void.
SEARCH_UNTIL_Y = -40
SEARCH_PREDICATE = "packpack:wreck_search"
# `forceload add` waits for the chunk to be generated (Lost Cities, Lost Worlds, and the neighbours the
# generation needs) on the thread that runs the server: 150 to 250 ms of freeze per wreck on a dev machine
# pinned to two cores, several times that on a CI runner. `packpack preload` takes the same ticket without waiting, the start function polls for the chunk every POLL_TICKS and builds when it is
# there. Wrecks are still started one after the other with this gap, so the main thread's share of finishing a
# chunk (a tick of 60 to 100 ms) never piles up with the next one.
START_GAP_TICKS = 20
POLL_TICKS = 2
WRECKS_STORAGE = "packpack:wrecks"


def tick_lines() -> list[str]:
    """Start the chain of wreck builds once; it carries itself on with `schedule`, which a save keeps."""
    return [f"execute unless data storage {WRECKS_STORAGE} queued run function packpack:wreck_queue"]


def queue_lines() -> list[str]:
    return [f"data modify storage {WRECKS_STORAGE} queued set value 1b",
            f"schedule function packpack:wreck_{WRECKS[0].name}_start {START_GAP_TICKS}t"]


def start_lines(index: int) -> list[str]:
    """Hold one wreck's chunk until it is built, then hand over to the next wreck after the gap."""
    w = WRECKS[index]
    flag = f"data storage {WRECKS_STORAGE} {w.name}"
    start = f"packpack:wreck_{w.name}_start"
    lines = [
        f"execute unless {flag} run packpack preload {w.x} {w.z}",
        f"execute unless {flag} if loaded {w.x} 0 {w.z} positioned {w.x} {SEARCH_FROM_Y} {w.z}"
        f" run function packpack:wreck_{w.name}_settle",
        f"execute unless {flag} run schedule function {start} {POLL_TICKS}t",
    ]
    if index + 1 < len(WRECKS):
        lines.append(f"execute if {flag} run schedule function packpack:wreck_{WRECKS[index + 1].name}_start {START_GAP_TICKS}t")
    return lines


def search_predicate() -> dict:
    return {"condition": "minecraft:location_check", "predicate": {"position": {"y": {"min": SEARCH_UNTIL_Y}}}}


def settle_lines(wreck: Wreck) -> list[str]:
    """Step down through the water until the block below is the floor, then build there."""
    build = f"function packpack:wreck_{wreck.name}"
    return [
        f"execute unless block ~ ~-1 ~ #{SINKS_TAG} run {build}",
        f"execute if block ~ ~-1 ~ #{SINKS_TAG} unless predicate {SEARCH_PREDICATE} run {build}",
        f"execute if block ~ ~-1 ~ #{SINKS_TAG} if predicate {SEARCH_PREDICATE} positioned ~ ~-1 ~"
        f" run function packpack:wreck_{wreck.name}_settle",
    ]


def finish_lines(wreck: Wreck) -> list[str]:
    return [f"data modify storage {WRECKS_STORAGE} {wreck.name} set value 1b", f"packpack release {wreck.x} {wreck.z}"]
