"""Crushed sub wrecks near spawn, the salvage that starts chapter 1.

The dredge needs an encased fan, the fan needs a propeller, and the propeller needs iron plates,
which only the dredge makes: so the first iron, copper and redstone come from these wrecks.
The survey sub also holds the mechanical press, whose own recipe needs an iron block nobody can make.
The council courier's stern still holds a relic thruster, the drive that gets the saucer moving.
Each wreck is one of tools/wreck_designs.py's intact subs, broken and bent by tools/wreck_templates/generate.py and
saved as a structure template. The worldgen datapack lays that template on the sea floor as it is, column by column
(WreckPlacer in the tweaks mod), the first time the wreck's chunks load, like the start sub.
"""

from __future__ import annotations

import functools
import random
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import nbt

Cell = tuple[int, int, int]

TEMPLATES = Path(__file__).resolve().parent / "wreck_templates"
BARREL_BLOCK = "minecraft:barrel"
# The template height of a cell that stands on the floor (WreckLayout.REST in the tweaks mod).
REST = 2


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
        ("packpack_tweaks:relic_hull", 6),
    )),
    Wreck("survey_sub", "Survey Sub", 40, -110, (
        ("minecraft:iron_ingot", 9), ("create:mechanical_press", 1), ("create:shaft", 4), ("create:cogwheel", 2),
        ("minecraft:clay_ball", 8), ("minecraft:redstone", 8), ("packpack_tweaks:relic_hull", 6),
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
    """Every cell the template places: the crushed hull, its debris, the barrel, the light and the courier's thruster."""
    return dict(template(wreck).cells)


def size(wreck: Wreck) -> Cell:
    return template(wreck).size


def barrel_cell(wreck: Wreck) -> Cell:
    (cell,) = template(wreck).find(BARREL_BLOCK)
    return cell


def template_id(wreck: Wreck) -> str:
    return f"packpack:wreck_{wreck.name}"


def build_function(wreck: Wreck) -> list[str]:
    """Lay the template on the floor as it is (WreckPlacer in the tweaks mod); the function fails while a column of it
    is not loaded, so the caller knows to try again."""
    return [f"return run packpack wreck {template_id(wreck)} {wreck.x} {wreck.z}"]


# `forceload add` waits for the chunk to be generated (Lost Cities, Lost Worlds, and the neighbours the
# generation needs) on the thread that runs the server: 150 to 250 ms of freeze per wreck on a dev machine
# pinned to two cores, several times that on a CI runner. `packpack preload` takes the same ticket without waiting, the
# start function polls for the chunk every POLL_TICKS and builds when it is there. Wrecks are still started one after
# the other with this gap, so the main thread's share of finishing a chunk (a tick of 60 to 100 ms) never piles up with
# the next one.
START_GAP_TICKS = 20
POLL_TICKS = 2
WRECKS_STORAGE = "packpack:wrecks"
# Where the wrecks are, for `packpack find`: the site (`[I; x, z]`) is written when the builds are queued and the loot
# barrel's block position (`[x, y, z]` doubles) by the tweaks mod's WreckPlacer when it lays a wreck, in a storage of
# its own because the setup check reads the flags of packpack:wrecks and takes it to be a flat compound.
SITES_STORAGE = "packpack:wreck_sites"


def tick_lines() -> list[str]:
    """Start the chain of wreck builds once; it carries itself on with `schedule`, which a save keeps."""
    return [f"execute unless data storage {WRECKS_STORAGE} queued run function packpack:wreck_queue"]


def queue_lines() -> list[str]:
    sites = [f"data modify storage {SITES_STORAGE} site.{w.name} set value [I; {w.x}, {w.z}]" for w in WRECKS]
    return [f"data modify storage {WRECKS_STORAGE} queued set value 1b", *sites,
            f"schedule function packpack:wreck_{WRECKS[0].name}_start {START_GAP_TICKS}t"]


def held_chunks(wreck: Wreck) -> list[tuple[int, int]]:
    """Every chunk the template covers: the placer reads the floor of every column and writes into them."""
    length, _, width = size(wreck)
    return sorted({(cx, cz) for cx in range(wreck.x >> 4, ((wreck.x + length - 1) >> 4) + 1)
                   for cz in range(wreck.z >> 4, ((wreck.z + width - 1) >> 4) + 1)})


def start_lines(index: int) -> list[str]:
    """Hold one wreck's chunks until it is built, then hand over to the next wreck after the gap."""
    w = WRECKS[index]
    flag = f"data storage {WRECKS_STORAGE} {w.name}"
    start = f"packpack:wreck_{w.name}_start"
    chunks = held_chunks(w)
    loaded = " ".join(f"if loaded {cx * 16} 0 {cz * 16}" for cx, cz in chunks)
    lines = [
        *(f"execute unless {flag} run packpack preload {cx * 16} {cz * 16}" for cx, cz in chunks),
        f"execute unless {flag} {loaded} if function packpack:wreck_{w.name} run function packpack:wreck_{w.name}_done",
        f"execute unless {flag} run schedule function {start} {POLL_TICKS}t",
    ]
    if index + 1 < len(WRECKS):
        lines.append(f"execute if {flag} run schedule function packpack:wreck_{WRECKS[index + 1].name}_start {START_GAP_TICKS}t")
    return lines


@dataclass
class Found:
    """A wreck read back from a world: the cells its columns lack, the columns standing on water, and the barrel."""
    barrel: Cell | None = None
    missing: list[Cell] = field(default_factory=list)
    floating: list[tuple[int, int]] = field(default_factory=list)
    barrel_buried: bool = False


def find(wreck: Wreck, state_name: Callable[[int, int, int], str | None], soft: Callable[[str], bool],
         barrels: tuple[str, ...] = (BARREL_BLOCK, "lootr:lootr_barrel"), search: range = range(-64, 120)) -> Found:
    """Look for a wreck laid column by column: each column of the template must stand whole at one height, the columns
    that reach down to the floor must stand on ground, and the barrel must have open water over it.
    state_name(x, y, z) is the block id there, or None where the world is not read."""
    columns: dict[tuple[int, int], dict[int, str]] = {}
    for (x, y, z), state in blocks(wreck).items():
        columns.setdefault((x, z), {})[y] = state.split("[", 1)[0]
    found = Found()
    for (cx, cz), cells in sorted(columns.items()):
        wx, wz = wreck.x + cx, wreck.z + cz
        names = {y: state_name(wx, y, wz) for y in search}

        def matches(name: str | None, want: str) -> bool:
            return name in barrels if want == BARREL_BLOCK else name == want

        low = min(cells)
        offsets = [o for o in range(search.start - low, search.stop - max(cells))
                   if all(matches(names.get(o + y), want) for y, want in cells.items())]
        if not offsets:
            found.missing.extend((wx, y, wz) for y in cells)
            continue
        offset = offsets[-1]
        if BARREL_BLOCK in cells.values():
            found.barrel = (wx, offset + low, wz)
            above = names.get(offset + low + 1)
            found.barrel_buried = above is None or not soft(above)
        if low <= REST:
            under = names.get(offset + low - 1)
            if under is None or soft(under):
                found.floating.append((wx, wz))
    return found


def done_lines(wreck: Wreck) -> list[str]:
    return [*patch_lines(wreck), f"data modify storage {WRECKS_STORAGE} {wreck.name} set value 1b",
            *(f"packpack release {cx * 16} {cz * 16}" for cx, cz in held_chunks(wreck))]


# Rich sea sediment lies in small patches around each wreck (the tweaks mod's `sediment_patch` feature, placed with
# /place feature), so the first wreck a player explores shows them the block before they craft any sediment.
# Two patches: one off the west end, where a player coming from the start first looks at the wreck, and one on
# another side.
PATCH_FEATURE = "packpack:rich_sea_sediment_patch"
PATCH_RADIUS = 2
PATCH_GAP = 3


def patch_offsets(wreck: Wreck) -> list[tuple[int, int]]:
    """Where each patch is centred, relative to the template's minimum corner: clear of the hull, one west and one on
    another side."""
    length, _, width = size(wreck)
    rng = random.Random(f"{wreck.name} sediment")
    west = (-PATCH_GAP - rng.randint(0, 2), rng.randint(0, width - 1))
    others = [
        (length - 1 + PATCH_GAP + rng.randint(0, 2), rng.randint(0, width - 1)),
        (rng.randint(1, length - 2), -PATCH_GAP - rng.randint(0, 2)),
        (rng.randint(1, length - 2), width - 1 + PATCH_GAP + rng.randint(0, 2)),
    ]
    return [west, rng.choice(others)]


def patch_lines(wreck: Wreck) -> list[str]:
    """The wreck is laid on the floor as it is, so each patch starts from the ocean floor at its own column."""
    return [f"execute positioned {wreck.x + x} 0 {wreck.z + z} positioned over ocean_floor "
            f"run place feature {PATCH_FEATURE} ~ ~-1 ~" for x, z in patch_offsets(wreck)]
