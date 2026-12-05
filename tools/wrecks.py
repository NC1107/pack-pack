"""Small sub wrecks near spawn, the salvage that starts chapter 1.

The dredge needs an encased fan, the fan needs a propeller, and the propeller needs iron plates,
which only the dredge makes: so the first iron, copper and redstone come from these wrecks.
The survey sub also holds the mechanical press, whose own recipe needs an iron block nobody can make.
The council courier's stern still holds a relic thruster, the drive that gets the saucer moving.
They are built by the worldgen datapack the first time their chunks load, like the start sub.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

Cell = tuple[int, int, int]

LENGTH, HEIGHT, WIDTH = 9, 4, 4
HULL = ("minecraft:waxed_weathered_cut_copper", "minecraft:waxed_oxidized_cut_copper", "minecraft:waxed_exposed_cut_copper")
LIGHT = "minecraft:sea_lantern"
BARREL = (2, 1, 1)
LIGHT_CELL = (0, 2, 2)
# Diving boots keep a diver on the floor, so the random tears (often knee high, or only in the roof) are not a way
# in: every hull is torn open in the bow beside its light, in line with the barrel.
BREACH = ((0, 1, 1), (0, 2, 1))
STERN = (LENGTH - 2, 1, 2)


@dataclass(frozen=True)
class Wreck:
    name: str
    title: str
    x: int
    z: int
    seed: int
    loot: tuple[tuple[str, int], ...]
    stern: str | None = None
    extra: dict = field(default_factory=dict)


WRECKS = (
    Wreck("supply_skiff", "Supply Skiff", 64, 24, 1, (
        ("create:propeller", 2), ("minecraft:iron_nugget", 18), ("minecraft:copper_ingot", 6),
        ("minecraft:redstone", 12), ("create:andesite_alloy", 4),
    )),
    Wreck("survey_sub", "Survey Sub", 40, -110, 2, (
        ("minecraft:iron_ingot", 9), ("create:mechanical_press", 1), ("create:shaft", 4), ("create:cogwheel", 2),
        ("minecraft:clay_ball", 8), ("minecraft:redstone", 8),
    )),
    Wreck("council_courier", "Council Courier", -120, 70, 3, (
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


def blocks(wreck: Wreck) -> dict[Cell, str]:
    """A flooded, holed copper hull lying a block deep in the sand, with its barrel and light."""
    rng = random.Random(wreck.seed)
    cells: dict[Cell, str] = {}
    for x in range(LENGTH):
        for y in range(HEIGHT):
            for z in range(WIDTH):
                shell = x in (0, LENGTH - 1) or y in (0, HEIGHT - 1) or z in (0, WIDTH - 1)
                torn = shell and y > 0 and rng.random() < 0.18
                cells[(x, y, z)] = rng.choice(HULL) if shell and not torn else "minecraft:water"
    for cell in BREACH:
        cells[cell] = "minecraft:water"
    cells[BARREL] = f'minecraft:barrel[facing=up]{{LootTable:"packpack:chests/wreck_{wreck.name}"}}'
    cells[LIGHT_CELL] = LIGHT
    if wreck.stern:
        cells[STERN] = wreck.stern
    return cells


def build_function(wreck: Wreck) -> list[str]:
    """Commands relative to the first water block above the sea floor under the wreck."""
    lines = [f"fill ~-1 ~ ~-1 ~{LENGTH} ~{HEIGHT} ~{WIDTH} minecraft:water"]
    lines += [f"setblock ~{x} ~{y - 1} ~{z} {block}" for (x, y, z), block in sorted(blocks(wreck).items())]
    return lines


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


# Rich sea sediment lies in small patches around each wreck (the tweaks mod's `sediment_patch` feature, placed with
# /place feature), so the first wreck a player explores shows them the block before they craft any sediment.
# Two patches: one by the breach in the west end, where a player first looks at the wreck, and one on another side.
PATCH_FEATURE = "packpack:rich_sea_sediment_patch"
PATCH_RADIUS = 1
PATCH_GAP = 3


def patch_offsets(wreck: Wreck) -> list[tuple[int, int]]:
    """Where each patch is centred, relative to the build origin: clear of the hull, one west and one on another side."""
    rng = random.Random(wreck.seed + 1000)
    west = (-PATCH_GAP - rng.randint(0, 2), rng.randint(0, WIDTH - 1))
    others = [
        (LENGTH - 1 + PATCH_GAP + rng.randint(0, 2), rng.randint(0, WIDTH - 1)),
        (rng.randint(1, LENGTH - 2), -PATCH_GAP - rng.randint(0, 2)),
        (rng.randint(1, LENGTH - 2), WIDTH - 1 + PATCH_GAP + rng.randint(0, 2)),
    ]
    return [west, rng.choice(others)]


def patch_lines(wreck: Wreck) -> list[str]:
    return [f"place feature {PATCH_FEATURE} ~{x} ~ ~{z}" for x, z in patch_offsets(wreck)]
