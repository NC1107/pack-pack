#!/usr/bin/env python3
"""Generate a patch of the ocean world and check the domes in it.

Runs the server installed by boot_server.py with Chunky, pre-generates a rectangle of dome slots (two side by side by
default) holding domes on the patched Lost Cities' 1024 block grid, then reads the region files and checks every dome: the glass
shell is complete, no air touches the water (in the dome or in its airlock's pier), there is no
other air in the water outside it, nothing floats in the drowned city between the domes, and the ground outside the rim is level with the ground inside.
Every dome stands on the bottom of a basin past the diving suit's rating: the airlock's door stands at the end of a
whole, dry pier at a docked sub's door height, just past the rating, the start sub docks level with it with her fins
either side of the pier, the ground in front of it opens to her, the basin's rim can be walked to, the slope has no
cliffs, and a walker held to the suit's depth stays a long way from the door. Nothing a pickaxe or a shovel breaks
stands between the sea and the air of a dome or its pier, so the airlock is the only way in. It also fails if a mod's biome shows up, since Lost
Cities does not build in those (that is how domes lost their glass before).

Chunks of any generation status are then read for what generation can leave around structures (see
worldgen_integrity.py): a structure reaching into the corridors Lost Worlds keeps clear along the dome grid, air left
inside a structure, and block entities whose block was overwritten.

The same patch is then read for what chapter 1's scarcity depends on (see worldgen_scan.py and early_tier.py): no ore,
no structure reaching into a dome, and no container outside a dome whose loot table can give out metal, diamonds, a
trident or TNT. The biome mix and Hybrid Aquatic's features that never place are only reported.
"""

from __future__ import annotations

import argparse
import collections
import json
import math
import re
import shutil
import subprocess
import sys
import threading
import time
import tomllib
from dataclasses import dataclass

import numpy as np

import boot_server
import build_worldgen as wg
import airlock_pier
import salvage
import vent_sites
import worldgen_integrity
import world_layers
import worldgen_scan
import wrecks
from downloads import cached_download
from e2e import airlock, census, terrain
from early_tier import is_ore_block
from region import Region, section_ids

WRECK_SEARCH = range(world_layers.MIN_Y, world_layers.WRECK_SEARCH_TOP_Y)
WRECK_BARRELS = ("minecraft:barrel", "lootr:lootr_barrel")
CHUNKY_URL = "https://cdn.modrinth.com/data/fALzjamp/versions/LuFhm4eU/Chunky-NeoForge-1.4.23.jar"
CHUNKY_SHA256 = "d72f235cf1f56f2c374f52c00bdda5034524b28142305a84cfc123a3f92ad274"
# Each slot has a dome about 80% of the time, except the first, which always has one.
# Dome slots on the patched Lost Cities' 64 chunk grid (build_worldgen.DOME_GRID_*): the first is at
# chunk (40, 8), the one nearest spawn, and they repeat every 1024 blocks.
FIRST_SLOT = world_layers.DOME_ORIGIN
SLOT_SPACING = world_layers.DOME_GRID
# Around the outermost slots, room for a dome's whole basin.
MARGIN = wg.BASIN_RIM_RADIUS + 40
# The patch also reaches back to the spawn, so the wrecks and the route to the first dome are read too: the leaks
# that matter most are the ones a player passes in chapter 1.
SPAWN_REACH = 160
# A vent field's ore and chimneys reach this far from its core, and the chunks round them must be generated too.
VENT_REACH = vent_sites.FIELD_RADIUS + 28
WINDOW = 135
Y_MIN, Y_MAX = world_layers.SCAN_BOTTOM_Y, world_layers.SCAN_TOP_Y
GROUND = {"sand", "gravel", "dirt", "grass_block", "clay"}
# What counts as a pass. Outside the shell the only air is the inside of the airlock's pier (stray_air), and no air
# outside it touches the water: a building's rooms reaching through the glass, or a sliver between the glass and the
# flooded sea, did both.
MAX_SHELL_MISSING = 0.01
# The floor is flat around a dome, so there is no water below it around the dome's edge.
MAX_WATER_UNDER_FLOOR = 20
RIM_GROUND = range(wg.DOME_FLOOR_Y - 2, wg.DOME_FLOOR_Y + 1)
# The airlock's door is just past the suit's rating at the eyes, at a docked sub's door height on its pier, and the basin's
# bottom at the pier's foot a few metres more: the sub is needed to reach it, but a diver who steps out of a sub moored
# in front of it, down her ladder and up the pier's, lives through the seconds of Deep Seas' pressure that takes.
DOOR_PAST_RATING_M = (1, 12)
FOOT_PAST_RATING_M = (5, 12)
# The start sub docks level with the door this close to it (airlock_pier.berth_gap), her fins either side of the pier.
MAX_BERTH_GAP = world_layers.BERTH_GAP_MAX
PLAYER_EYE_HEIGHT = 1.62
# A sub moors over the basin's bottom in front of the door: a block of ground this big and level, with water over it
# from the floor to the top of her fin over her keel, DOCK_CLEARANCE blocks over the floor.
PLATFORM_FROM, PLATFORM_TO, PLATFORM_HALF = 3, 15, 6
SUB_HEIGHT = world_layers.DOCK_CLEARANCE + 16
MIN_PLATFORM_SHARE = 0.9
# Of those columns, the share with open water over them. Reefs grow on the bottom in the warm ocean, and coral blocks,
# sea pickles and the odd ruin block stand on a few of them: the sub moors among them, they are not the terrain's shape.
MIN_OPEN_SHARE = 0.8
# The biggest step between neighbouring columns on the way down a basin, which a walker can climb without a ladder.
MAX_BASIN_STEP = 2
# Drowned cities and rubble stand on the slope too, so a few steps are theirs and not the terrain's.
MAX_STEEP_SHARE = 0.005
# How far, at least, a walker held to the suit's depth stays from the door: the walk on to it under Deep Seas' pressure
# is past what a full health bar lasts.
MIN_EXPOSED_WALK = 60
# What a survival player in chapter 1 cannot break: dome glass needs a netherite-grade pickaxe.
UNBREAKABLE = {"packpack_tweaks:dome_glass", "packpack_tweaks:dome_hull", "packpack_tweaks:dome_airlock", "minecraft:bedrock", "minecraft:barrier"}
AIR = {"minecraft:air", "minecraft:cave_air", "minecraft:light"}
# Hills and trenches on the plain can cut a ring round the rim in places.
MIN_RIM_WALKABLE = 0.7
# The drowned city between the first two domes, clear of their shells.
BETWEEN = (992, -32, 320)
MAX_FLOATING = 200
# No block entity is left under a block that cannot hold it. A few single air blocks stay sealed inside structure pieces
# (a trapdoor and lichen around one).
MAX_STRUCTURE_AIR = 20


@dataclass(frozen=True)
class Area:
    """The rectangle that is generated and checked: `across` dome slots east and `down` south.
    Two side by side is enough for every pull request, the rare things (a village dome, a dome
    missing glass) need the wider square of the weekly soak."""
    across: int = 2
    down: int = 1

    @property
    def ravine_sites(self) -> list[tuple[int, int]]:
        """The nearest vent field and the site whose ravine leads into it: one whole ravine and both its chambers."""
        first = vent_sites.site(0, 0)
        sources = [vent_sites.site(*cell) for cell in ((0, -1), (-1, 0)) if world_layers.ravine_target(*cell) == (0, 0)]
        return [first, *sources]

    @property
    def bounds(self) -> tuple[int, int, int, int]:
        """min x, min z, max x, max z in blocks: the dome slots with their basins, the start, and the nearest vent field
        with the ravine that reaches it from the next site."""
        x0, z0 = FIRST_SLOT
        sites = self.ravine_sites
        return (min(x0 - MARGIN, -SPAWN_REACH, *(x - VENT_REACH for x, _ in sites)), min(z0 - MARGIN, -SPAWN_REACH, *(z - VENT_REACH for _, z in sites)),
                max(x0 + SLOT_SPACING * (self.across - 1) + MARGIN, *(x + VENT_REACH for x, _ in sites)),
                max(z0 + SLOT_SPACING * (self.down - 1) + MARGIN, *(z + VENT_REACH for _, z in sites)))

    @property
    def vents(self) -> list[tuple[int, int]]:
        """The vent fields that lie whole in the area."""
        min_x, min_z, max_x, max_z = self.bounds
        return vent_sites.sites(min_x + VENT_REACH, min_z + VENT_REACH, max_x - VENT_REACH, max_z - VENT_REACH)

    @property
    def domes(self) -> list[tuple[int, int]]:
        x0, z0 = FIRST_SLOT
        return [(x0 + SLOT_SPACING * i, z0 + SLOT_SPACING * j) for i in range(self.across) for j in range(self.down)]

    def chunks(self, step: int = 1):
        min_x, min_z, max_x, max_z = self.bounds
        return ((cx, cz) for cx in range(min_x >> 4, (max_x >> 4) + 1, step)
                for cz in range(min_z >> 4, (max_z >> 4) + 1, step))


CHUNK_ERROR = re.compile(r"Error generating chunk -?\d+,-?\d+: .{0,160}")
# Sand or gravel resting on water or air falls as soon as its chunk updates: thousands of
# falling block entities once hills in drowned cities hung over flooded ruins.
MAX_LOOSE_OVER_WATER = 20


def neoforge_version() -> str:
    return tomllib.loads(boot_server.PACK_TOML.read_text("utf-8"))["versions"]["neoforge"]


LOG_TAIL_LINES = 40


def use_seed(seed: str) -> None:
    """Point the boot test server at another world seed for the next generation."""
    properties = boot_server.SERVER / "server.properties"
    text = re.sub(r"(?m)^level-seed=.*$", f"level-seed={seed}", properties.read_text())
    properties.write_text(text)


def pregenerate(java: str, area: Area) -> tuple[float, list[str]]:
    """Generate the test square; return how many chunks a second that took and the chunks that
    failed to generate (a failed chunk is left out of the world, e.g. a hole in a dome)."""
    mods = boot_server.SERVER / "mods"
    jar = mods / "chunky.jar"
    shutil.copy(cached_download(CHUNKY_URL, CHUNKY_SHA256), jar)
    shutil.rmtree(boot_server.SERVER / "world", ignore_errors=True)
    shutil.rmtree(boot_server.SERVER / "config" / "chunky" / "tasks", ignore_errors=True)
    finished = threading.Event()
    started = None
    failed = []
    ended_by = ""
    tail: collections.deque[str] = collections.deque(maxlen=LOG_TAIL_LINES)
    try:
        proc = subprocess.Popen(boot_server.server_command(java, neoforge_version()), cwd=boot_server.SERVER,
                                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                text=True, encoding="utf-8", errors="replace")
        assert proc.stdin and proc.stdout
        for line in proc.stdout:
            tail.append(line.rstrip())
            if error := CHUNK_ERROR.search(line):
                failed.append(error.group(0))
            if boot_server.DONE_LINE.search(line):
                started = time.monotonic()
                min_x, min_z, max_x, max_z = area.bounds
                proc.stdin.write(f"chunky world minecraft:overworld\nchunky shape rectangle\n"
                                 f"chunky center {(min_x + max_x) // 2} {(min_z + max_z) // 2}\n"
                                 f"chunky radius {(max_x - min_x) // 2} {(max_z - min_z) // 2}\nchunky start\n")
                proc.stdin.flush()
            if re.search(r"\[Chunky\] Task (finished|stopped|cancelled)", line) or "Preparing crash report" in line:
                elapsed = time.monotonic() - (started or time.monotonic())
                ended_by = line.strip()
                finished.set()
                proc.stdin.write("save-all flush\nstop\n")
                proc.stdin.flush()
        proc.wait(timeout=120)
    finally:
        jar.unlink(missing_ok=True)
    if not finished.is_set() or "Task finished" not in ended_by:
        # A crash or a stopped task used to pass as done, and the checks then read a world of a few chunks: a CI run
        # reported "no domes generated" for a seed whose domes are fine, with nothing to say why
        raise SystemExit(f"pre-generation did not finish: {ended_by or 'the server stopped first'}\n" + "\n".join(tail))
    chunks = sum(1 for _ in area.chunks())
    return chunks / max(elapsed, 1e-6), failed


def load(region: Region, x0: int, z0: int, size: int, classify=None) -> np.ndarray:
    """Block classes in a box: 0 other, 1 glass, 2 air, 3 water, 4 ground (or classify's own)."""
    classify = classify or classify_block
    blocks = np.zeros((size, Y_MAX - Y_MIN, size), np.uint8)
    for cx in range(x0 >> 4, ((x0 + size - 1) >> 4) + 1):
        for cz in range(z0 >> 4, ((z0 + size - 1) >> 4) + 1):
            chunk = region.chunk(cx, cz)
            if not chunk:
                continue
            for section in chunk["sections"]:
                sy = section["Y"] * 16
                if sy + 16 <= Y_MIN or sy >= Y_MAX:
                    continue
                palette, ids = section_ids(section)
                code = np.array([classify(b) for b in palette], np.uint8)[ids]
                xa, xb = max(cx * 16, x0), min(cx * 16 + 16, x0 + size)
                za, zb = max(cz * 16, z0), min(cz * 16 + 16, z0 + size)
                for ly in range(16):
                    y = sy + ly
                    if Y_MIN <= y < Y_MAX:
                        blocks[xa - x0:xb - x0, y - Y_MIN, za - z0:zb - z0] = \
                            code[ly][za - cz * 16:zb - cz * 16, xa - cx * 16:xb - cx * 16].T
    return blocks


def classify_block(block: str) -> int:
    name = block.split(":", 1)[1]
    if "glass" in name and "pane" not in name:
        return 1
    if name in ("air", "light"):
        return 2
    if name == "water":
        return 3
    return 4 if name in GROUND else 0


def fit_sphere(blocks: np.ndarray, origin: np.ndarray) -> tuple[np.ndarray, float]:
    points = np.argwhere(blocks == 1)
    points = points[points[:, 1] + Y_MIN >= 0] + origin + 0.5
    for _ in range(2):
        a = np.c_[2 * points, np.ones(len(points))]
        solution = np.linalg.lstsq(a, (points ** 2).sum(1), rcond=None)[0]
        centre = solution[:3]
        radius = float(np.sqrt(solution[3] + centre @ centre))
        points = points[np.abs(np.linalg.norm(points - centre, axis=1) - radius) < 4]
    return centre, radius


def touching(mask: np.ndarray) -> np.ndarray:
    """Cells with a face neighbour in mask."""
    padded = np.pad(mask, 1)
    return (padded[2:, 1:-1, 1:-1] | padded[:-2, 1:-1, 1:-1] | padded[1:-1, 2:, 1:-1]
            | padded[1:-1, :-2, 1:-1] | padded[1:-1, 1:-1, 2:] | padded[1:-1, 1:-1, :-2])


def open_to_sea(blocks: np.ndarray) -> np.ndarray:
    """Cells with nothing but water between them and the top of the box."""
    water = blocks == 3
    return np.flip(np.logical_and.accumulate(np.flip(water, 1), 1), 1)


def check_dome(region: Region, gx: int, gz: int) -> dict:
    origin = np.array([gx - WINDOW, Y_MIN, gz - WINDOW])
    blocks = load(region, gx - WINDOW, gz - WINDOW, 2 * WINDOW)
    # The airlock's pier brings some glass too, but it stays below y 0 while a dome rises far above.
    if (blocks[:, -Y_MIN:, :] == 1).sum() < 5000:
        return {"dome": [gx, gz], "present": False}
    centre, radius = fit_sphere(blocks, origin)

    n = 4000
    k = np.arange(n) + 0.5
    phi, theta = np.arccos(1 - k / n), np.pi * (1 + 5 ** 0.5) * k
    directions = np.c_[np.sin(phi) * np.cos(theta), np.cos(phi), np.sin(phi) * np.sin(theta)]
    directions = directions[directions[:, 1] > np.sin(np.radians(8))]
    missing = 0
    for d in directions:
        cells = ((centre + np.outer(np.arange(radius - 3, radius + 2, 0.5), d)) - origin).astype(int)
        inside = cells[((cells >= 0) & (cells < blocks.shape)).all(1)]
        missing += not (blocks[tuple(inside.T)] == 1).any()

    x, y, z = np.indices(blocks.shape)
    distance = np.sqrt((x + origin[0] + 0.5 - centre[0]) ** 2 + (y + Y_MIN + 0.5 - centre[1]) ** 2
                       + (z + origin[2] + 0.5 - centre[2]) ** 2)
    air = blocks == 2
    outside = (distance > radius + 0.7) & (y + Y_MIN < 150)
    air_outside = [tuple(int(v) for v in cell) for cell in np.argwhere(air & outside) + origin]
    # Inside the shell air meets water at ponds and fountains, outside it only at a leak.
    leaks = [tuple(int(v) for v in cell) for cell in np.argwhere(air & outside & touching(blocks == 3)) + origin]
    horizontal = np.sqrt((x + origin[0] + 0.5 - centre[0]) ** 2 + (z + origin[2] + 0.5 - centre[2]) ** 2)
    # Only around the edge: inside, cellars and pools of the city's buildings hold water. A gap
    # under the floor is open to the sea above; flooded rooms of a buried building are not.
    edge = (horizontal > radius - 2) & (horizontal < radius + 10)
    under_floor = int(((blocks == 3) & open_to_sea(blocks) & (y + Y_MIN < RIM_GROUND.start) & edge).sum())

    rim = []
    for angle in np.radians(np.arange(15, 360, 30)):
        column = blocks[int(centre[0] + (radius + 6) * np.cos(angle) - origin[0]), :,
                        int(centre[2] + (radius + 6) * np.sin(angle) - origin[2])]
        ground = np.where(column == 4)[0]
        rim.append(int(ground.max() + Y_MIN) if len(ground) else None)

    shell_missing = missing / len(directions)
    problems = []
    if shell_missing > MAX_SHELL_MISSING:
        problems.append(f"{shell_missing:.1%} of the shell is missing")
    if leaks:
        problems.append(f"{len(leaks)} air blocks outside the shell touch the water, the first at {leaks[0]}")
    if under_floor > MAX_WATER_UNDER_FLOOR:
        problems.append(f"{under_floor} water blocks below the floor around the dome")
    if sum(h in RIM_GROUND for h in rim if h is not None) < 10:
        problems.append(f"ground outside the rim is not level with the dome: {rim}")
    return {"dome": [gx, gz], "present": True, "centre": [round(float(centre[0]), 1), round(float(centre[2]), 1)],
            "radius": round(radius, 1), "shell_missing": round(shell_missing, 4),
            "air_outside": air_outside, "leaks": len(leaks), "water_under_floor": under_floor, "rim_ground": rim, "problems": problems}


def stray_air(dome: dict) -> list[tuple[int, int, int]]:
    """The air outside a dome's shell that is not the inside of its airlock's pier."""
    door = (dome.get("basin") or {}).get("door")
    pier = set()
    if door:
        centre = tuple(dome["centre"])
        pier = {cell for cell, kind in airlock_pier.cells(tuple(door), airlock_pier.out_of(centre, tuple(door))).items()
                if kind == airlock_pier.INSIDE}
    return [cell for cell in dome["air_outside"] if cell not in pier]


def eye_depth_m(floor_y: int) -> float:
    """How deep, in metres of water over the eyes, a player is who stands on a floor whose first water block is floor_y."""
    return wg.SEA_LEVEL - (floor_y + PLAYER_EYE_HEIGHT)


def walkable_floor_y() -> int:
    """The lowest first water block of a floor a player can stand on with the eyes still inside the suit's rating."""
    return math.ceil(wg.SEA_LEVEL - wg.suit_depth_metres() - PLAYER_EYE_HEIGHT)


def ground_tops(blocks: np.ndarray) -> np.ndarray:
    """The y of the highest ground block of every column of a box, or Y_MIN where there is none."""
    ground = blocks == 4
    top = ground.shape[1] - 1 - np.argmax(ground[:, ::-1, :], axis=1)
    return np.where(ground.any(axis=1), top + Y_MIN, Y_MIN)


def floor_tops(blocks: np.ndarray) -> np.ndarray:
    """The y of the first block under the water of every column when it is ground, NaN where something else
    stands on the floor (a building, coral, a wreck) so that it is not mistaken for the terrain's own shape."""
    first = blocks.shape[1] - 1 - np.argmax(blocks[:, ::-1, :] != 3, axis=1)
    surface = np.take_along_axis(blocks, first[:, None, :], axis=1)[:, 0, :]
    return np.where(surface == 4, first + Y_MIN, np.nan)


def steep_share(tops: np.ndarray, region: np.ndarray) -> tuple[float, int]:
    """The share of neighbouring floor columns in the region whose heights differ by more than MAX_BASIN_STEP,
    and the largest difference."""
    steps = []
    for axis in (0, 1):
        both = region[:-1] if axis == 0 else region[:, :-1]
        difference = np.abs(np.diff(tops, axis=axis))[both]
        steps.append(difference[np.isfinite(difference)])
    steps = np.concatenate(steps)
    return float((steps > MAX_BASIN_STEP).mean()), int(steps.max())


def flood(passable: np.ndarray, seeds: np.ndarray) -> np.ndarray:
    """The cells joined to a seed through passable cells, steps of one cell along an axis."""
    reached = seeds & passable
    frontier = np.argwhere(reached)
    while len(frontier):
        found = []
        for axis in range(passable.ndim):
            for step in (1, -1):
                cells = frontier.copy()
                cells[:, axis] += step
                cells = cells[((cells >= 0) & (cells < passable.shape)).all(1)]
                index = tuple(cells.T)
                fresh = passable[index] & ~reached[index]
                cells = cells[fresh]
                reached[tuple(cells.T)] = True
                found.append(cells)
        frontier = np.unique(np.concatenate(found), axis=0)
    return reached


def reachable_on_foot(walkable: np.ndarray, seeds: np.ndarray) -> np.ndarray:
    """The columns joined to a seed through walkable columns, steps of one column north, south, east or west."""
    return flood(walkable, seeds)


def check_basin(region: Region, dome: dict) -> dict:
    """The airlock's pier is whole and its door just past the suit's rating, the ground in front of it opens to a parked
    sub, the basin's bottom is past the rating all round, its rim can be walked to, the slope has no cliffs, and a walker
    held to the suit's depth stays a long way from the door."""
    cx, cz = dome["centre"]
    reach = wg.BASIN_RIM_RADIUS + 40
    x0, z0 = int(cx) - reach, int(cz) - reach
    size = 2 * reach
    blocks = load(region, x0, z0, size)
    # A sub settles onto sea plants and coral fans, so they do not spoil a mooring.
    moorable = load(region, x0, z0, size, lambda block: 3 if terrain.is_soft(block) else classify_block(block))
    tops = ground_tops(blocks)
    xs, zs = np.meshgrid(np.arange(size) + x0 + 0.5, np.arange(size) + z0 + 0.5, indexing="ij")
    distance = np.hypot(xs - cx, zs - cz)
    # The door faces the world's origin, so it is on the west of a dome or, further south than east, on its north.
    doors = airlock.door_blocks(boot_server.SERVER / "world" / "region", (int(cx) - 120, int(cz) - 120, int(cx) + 40, int(cz) + 40))
    door = airlock.lowest_door(doors)
    problems = []
    rating = wg.suit_depth_metres()
    depth = platform = open_water = pier = None
    if door is None:
        problems.append(f"found {len(doors)} airlock door blocks, not one door of two")
    else:
        depth = eye_depth_m(door[1])
        low, high = (rating + margin for margin in DOOR_PAST_RATING_M)
        if not low <= depth <= high:
            problems.append(f"the airlock is {depth:.1f} m down at the eyes, it should be {DOOR_PAST_RATING_M[0]} to "
                            f"{DOOR_PAST_RATING_M[1]} m past the suit's {rating} m")
        pier = check_pier(region, door, (cx, cz), tops[door[0] - x0, door[2] - z0])
        problems.extend(pier.pop("problems"))
        platform, open_water = airlock_platform(moorable, tops, (door[0] - x0, door[1], door[2] - z0), (cx - x0, cz - z0))
        if platform < MIN_PLATFORM_SHARE:
            problems.append(f"only {platform:.0%} of the ground in front of the airlock is flat at the door's level, "
                            f"a sub cannot moor there")
        if open_water < MIN_OPEN_SHARE:
            problems.append(f"only {open_water:.0%} of the ground in front of the airlock has open water over it, "
                            f"a sub cannot moor there")
    outside = distance > dome["radius"] + 2
    bottom = outside & (distance < wg.BASIN_FLOOR_RADIUS)
    bottom_depth = eye_depth_m(int(np.median(tops[bottom])) + 1)
    if bottom_depth <= rating:
        problems.append(f"the basin's bottom is {bottom_depth:.0f} m down, inside the suit's {rating} m")
    walkable = outside & (tops + 1 >= walkable_floor_y())
    rim = (distance > wg.BASIN_RIM_RADIUS + 10) & (distance < wg.BASIN_RIM_RADIUS + 30)
    reached = reachable_on_foot(walkable, rim)
    rim_share = float((reached & rim).sum() / rim.sum())
    if rim_share < MIN_RIM_WALKABLE:
        problems.append(f"only {rim_share:.0%} of the basin's rim can be walked to from the rest of it")
    slope = outside & (distance > wg.BASIN_FLOOR_RADIUS) & (distance < wg.BASIN_RIM_RADIUS)
    steep, steps = steep_share(floor_tops(blocks), slope)
    if steep > MAX_STEEP_SHARE:
        problems.append(f"{steep:.1%} of the basin's slope rises more than {MAX_BASIN_STEP} blocks in one, "
                        f"the highest by {steps}")
    target = (door[0] + 0.5, door[2] + 0.5) if door else (cx, cz)
    exposed = float(np.hypot(xs - target[0], zs - target[1])[reached].min()) if reached.any() else float("inf")
    if exposed < MIN_EXPOSED_WALK:
        problems.append(f"a walker within the suit's depth gets within {exposed:.0f} blocks of the "
                        f"{'airlock' if door else 'dome'}, it should be {MIN_EXPOSED_WALK}")
    return {"door": list(door) if door else None, "airlock_depth_m": None if depth is None else round(depth, 1), "pier": pier,
            "platform": None if platform is None else round(platform, 3),
            "open_water": None if platform is None else round(open_water, 3), "bottom_depth_m": round(bottom_depth, 1),
            "rim_walkable": round(rim_share, 3), "steep_share": round(steep, 4), "max_step": steps,
            "exposed_walk": round(exposed, 1), "problems": problems}


def seal_class(block: str) -> int:
    """0 what a player cannot break, 1 air, 2 water, 3 anything else."""
    name = block.split("[", 1)[0]
    return 0 if name in UNBREAKABLE else 1 if name in AIR else 2 if name == "minecraft:water" else 3


def check_sealed(region: Region, dome: dict) -> dict:
    """The cells of air in a dome or its airlock's pier that the sea reaches through blocks a player can break: each one
    is a way in past the airlock door."""
    cx, cz = dome["centre"]
    reach = int(dome["radius"]) + world_layers.AIRLOCK_PIER + 12
    x0, z0 = int(cx) - reach, int(cz) - reach
    size = 2 * reach
    blocks = load(region, x0, z0, size, seal_class)
    x, y, z = np.indices(blocks.shape, sparse=True)
    distance = np.sqrt((x + x0 + 0.5 - cx) ** 2 + (y + Y_MIN + 0.5 - wg.DOME_FLOOR_Y) ** 2 + (z + z0 + 0.5 - cz) ** 2)
    sea = flood((blocks == 2) | (blocks == 3), (blocks == 2) & (distance > dome["radius"] + world_layers.AIRLOCK_PIER + 2))
    # The pier's air is the dome's, joined to it through the vestibule; a pocket a structure left in the sea is not.
    air = blocks == 1
    dome_air = flood(air, air & (distance < dome["radius"] / 2))
    breached = np.argwhere(dome_air & touching(sea))
    return {"breaches": len(breached),
            "first": [[int(c[0]) + x0, int(c[1]) + Y_MIN, int(c[2]) + z0] for c in breached[:5]]}


# What a frozen ocean's own features and surface rules leave: nothing of it belongs on a dome's ground.
ICE_BLOCKS = {"minecraft:ice", "minecraft:packed_ice", "minecraft:blue_ice", "minecraft:frozen_ocean_ice"}
SNOW_BLOCKS = {"minecraft:snow_block", "minecraft:powder_snow"}
MAX_ICE_IN_DOME = 0


def ice_class(block: str) -> int:
    return 1 if block in ICE_BLOCKS or block in SNOW_BLOCKS else 0


def ice_in_dome(region: Region, dome: dict) -> int:
    """Blocks of ice or snow inside a dome's glass. Vanilla's frozen ocean surface rule fills the air of a column with
    pillars of packed ice up to its noise sea level, which for the pack's noise settings is inside every dome."""
    cx, cz = dome["centre"]
    reach = int(dome["radius"]) + 2
    x0, z0 = int(cx) - reach, int(cz) - reach
    blocks = load(region, x0, z0, 2 * reach, ice_class)
    x, y, z = np.indices(blocks.shape, sparse=True)
    distance = np.sqrt((x + x0 + 0.5 - cx) ** 2 + (y + Y_MIN + 0.5 - wg.DOME_FLOOR_Y) ** 2 + (z + z0 + 0.5 - cz) ** 2)
    return int(((blocks == 1) & (distance < dome["radius"] - 1)).sum())


def airlock_platform(blocks: np.ndarray, tops: np.ndarray, door: tuple[int, int, int],
                     centre: tuple[float, float]) -> tuple[float, float]:
    """The share of the columns in a square in front of the door (on the side away from the dome) whose ground is the
    basin's bottom, and the share whose water is also open to the sea over a docked sub's height."""
    x, _, z = door
    out = airlock_pier.out_of(centre, door)
    side = (-out[1], out[0])
    cells = [(x + out[0] * d + side[0] * across, z + out[1] * d + side[1] * across)
             for d in range(PLATFORM_FROM, PLATFORM_TO) for across in range(-PLATFORM_HALF, PLATFORM_HALF + 1)]
    floor_y = wg.BASIN_SEABED_Y + 1 - Y_MIN
    level = [(cx, cz) for cx, cz in cells if tops[cx, cz] == wg.BASIN_SEABED_Y]
    open_water = sum(1 for cx, cz in level if (blocks[cx, floor_y:floor_y + SUB_HEIGHT, cz] == 3).all())
    return len(level) / len(cells), open_water / len(cells)


def pier_class(block: str) -> int:
    """0 what a player cannot break, 1 air, 2 water, 3 a ladder, 4 anything else."""
    name = block.split("[", 1)[0]
    if name in UNBREAKABLE:
        return 0
    return 1 if name in AIR else 2 if name == "minecraft:water" else 3 if name == "minecraft:ladder" else 4


def collides(block: str) -> bool:
    """Whether a docked sub's hull is kept off a block: anything with collision but the reef, which the helm clears."""
    name = block.split("[", 1)[0]
    return name not in AIR and name not in ("minecraft:water", "minecraft:bubble_column") and not terrain.is_soft(name)


def check_pier(region: Region, door: tuple[int, int, int], centre: tuple[float, float], foot_top: int) -> dict:
    """The airlock's pier as airlock_pier lays it out: the frame, the support and the door are whole and unbreakable, the
    inside is dry air from the dome to the door, the ladder climbs the pier's head, the door stands a docked sub's door
    height over the sea floor at the pier's foot, and the start sub docks level with it close in, every hull block clear
    of the pier, the glass and the floor."""
    out = airlock_pier.out_of(centre, door)
    blueprint = airlock_pier.cells(door, out)
    xs, zs = [c[0] for c in blueprint], [c[2] for c in blueprint]
    span = max(max(xs) - min(xs), max(zs) - min(zs)) + 1
    x0, z0 = min(xs), min(zs)
    classes = load(region, x0, z0, span, pier_class)
    wrong = collections.Counter()
    first = {}
    cache = airlock_pier.cache_cell(door, out)
    for cell, kind in blueprint.items():
        if cell == cache or cell == (cache[0], cache[1] + 1, cache[2]):
            continue
        found = int(classes[cell[0] - x0, cell[1] - Y_MIN, cell[2] - z0])
        expected = (0,) if kind in airlock_pier.SEALING else (1,) if kind == airlock_pier.INSIDE else \
            (3,) if kind == airlock_pier.LADDER else (0, 4)
        if found not in expected:
            wrong[kind] += 1
            first.setdefault(kind, list(cell))
    problems = []
    if wrong[airlock_pier.INSIDE]:
        problems.append(f"{wrong[airlock_pier.INSIDE]} cells inside the airlock's pier are not dry air, the first at {first['inside']}")
    if broken := sum(wrong[k] for k in airlock_pier.SEALING):
        problems.append(f"{broken} cells of the pier's frame, support or door are not unbreakable, the first at "
                        f"{next(first[k] for k in airlock_pier.SEALING if k in first)}")
    if wrong[airlock_pier.STEP]:
        problems.append(f"{wrong[airlock_pier.STEP]} steps up the pier are missing, the first at {first['step']}")
    if wrong[airlock_pier.LADDER]:
        problems.append(f"{wrong[airlock_pier.LADDER]} cells of the ladder up the pier's head are missing, the first at {first['ladder']}")
    height = int(door[1] - (foot_top + 1))
    wanted = world_layers.DOCK_CLEARANCE + world_layers.SUB_DOOR_OVER_KEEL
    if height != wanted:
        problems.append(f"the airlock door is {height} blocks over the sea floor at the pier's foot, a docked sub's side door is {wanted}")
    rating = wg.suit_depth_metres()
    foot = eye_depth_m(foot_top + 1)
    low, high = (rating + margin for margin in FOOT_PAST_RATING_M)
    if not low <= foot <= high:
        problems.append(f"the sea floor at the pier's foot is {foot:.1f} m down at the eyes, it should be {FOOT_PAST_RATING_M[0]} "
                        f"to {FOOT_PAST_RATING_M[1]} m past the suit's {rating} m")
    hull = airlock_pier.sub_hull()
    reach = airlock_pier.GAP_MAX + 30
    bx0, bz0 = door[0] - reach, door[2] - reach
    solid = load(region, bx0, bz0, 2 * reach, lambda block: 1 if collides(block) else 0)

    def is_solid(cell):
        i, j, k = cell[0] - bx0, cell[1] - Y_MIN, cell[2] - bz0
        return 0 <= i < solid.shape[0] and 0 <= j < solid.shape[1] and 0 <= k < solid.shape[2] and bool(solid[i, j, k])

    gap = airlock_pier.berth_gap(door, out, is_solid, hull)
    if gap is None or gap > MAX_BERTH_GAP:
        problems.append(f"the start sub cannot dock level with the airlock door within {MAX_BERTH_GAP} blocks of it "
                        f"(nearest clear gap {gap}), every hull block {world_layers.DOCK_CLEARANCE} clear of anything solid")
    return {"door_over_floor": height, "foot_depth_m": round(float(foot), 1), "berth_gap": gap,
            "wrong": dict(wrong), "problems": problems}


FALLING_GROUND = {"sand", "red_sand", "gravel", "suspicious_sand", "suspicious_gravel"}


def falls_or_open(block: str) -> int:
    """1 for blocks that fall when nothing holds them up, 2 for air and water, 0 otherwise."""
    name = block.split(":", 1)[1]
    return 1 if name in FALLING_GROUND else 2 if name in ("air", "water") else 0


def loose_over_water(region: Region) -> int:
    """Sand and gravel in the drowned city with water or air directly below them."""
    x0, z0, size = BETWEEN
    blocks = load(region, x0, z0, size, falls_or_open)
    return int(((blocks[:, 1:, :] == 1) & (blocks[:, :-1, :] == 2)).sum())


def holes_in_bedrock(region: Region, area: Area) -> dict[tuple[int, int], int]:
    """Per chunk of the test area, the blocks of the world's bottom layer that are not bedrock. Sand there has
    the void under it and falls out of the world with everything above it."""
    holes: dict[tuple[int, int], int] = {}
    for cx, cz in area.chunks():
        chunk = region.chunk(cx, cz)
        if not chunk:
            continue
        bottom = min(chunk["sections"], key=lambda section: section["Y"])
        palette, ids = section_ids(bottom)
        missing = int((np.array([b.split("[")[0] != "minecraft:bedrock" for b in palette])[ids[0]]).sum())
        if missing:
            holes[(cx, cz)] = missing
    return holes


def hollows_under_floor(region: Region, area: Area) -> dict[tuple[int, int], int]:
    """Per chunk of the test area, the blocks of the rock under the deepest sand that are air, water or missing from the
    save. The world is solid from the lowest sea floor's sand down to the world's bottom: a pocket there would be a
    place a player could dig into or a flood could reach, and a missing section is void."""
    last_section = (world_layers.SEA_FLOOR_MIN_Y - world_layers.SAND_DEPTH - 16) >> 4
    under_ravine = (world_layers.VENT_FLOOR_Y - 16) >> 4
    near_ravine = set(ravine_chunks(area))
    hollow: dict[tuple[int, int], int] = {}
    for cx, cz in area.chunks():
        chunk = region.chunk(cx, cz)
        if not chunk:
            continue
        by_y = {section["Y"]: section for section in chunk["sections"]}
        open_blocks = 0
        wanted = range(world_layers.MIN_Y >> 4, (under_ravine if (cx, cz) in near_ravine else last_section) + 1)
        for sy in wanted:
            if sy not in by_y:
                open_blocks += 4096
                continue
            palette, ids = section_ids(by_y[sy])
            fluid_or_air = np.array([b.split("[")[0].removeprefix("minecraft:") in ("air", "cave_air", "void_air", "water")
                                     for b in palette])
            open_blocks += int(fluid_or_air[ids].sum())
        if open_blocks:
            hollow[(cx, cz)] = open_blocks
    return hollow


def floating_blocks(region: Region) -> int:
    """Solid blocks in the drowned city that do not connect to the sea floor.

    Contact along an edge or a corner counts: coral trees and claws branch out diagonally.
    """
    x0, z0, size = BETWEEN
    blocks = load(region, x0, z0, size)
    solid = (blocks != 2) & (blocks != 3)
    supported = solid.copy()
    supported[:, 1:, :] = False
    while True:
        grow = solid & ~supported & touching_any_way(supported)
        if not grow.any():
            return int((solid & ~supported).sum())
        supported |= grow


def touching_any_way(mask: np.ndarray) -> np.ndarray:
    """Cells with a neighbour in mask through a face, an edge or a corner."""
    padded = np.pad(mask, 1)
    near = np.zeros_like(mask)
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            for dz in (-1, 0, 1):
                if dx or dy or dz:
                    near |= padded[1 + dx:1 + dx + mask.shape[0], 1 + dy:1 + dy + mask.shape[1],
                                   1 + dz:1 + dz + mask.shape[2]]
    return near


FROZEN_BIOMES = ("minecraft:frozen_ocean", "minecraft:deep_frozen_ocean")


def start_biomes(region: Region) -> dict[str, int]:
    """The biomes of the chunks within SPAWN_REACH of the start, by how many chunks hold each. The tweaks mod's
    StartBiome keeps frozen oceans out of a wider disc than this, so none may be here on any seed."""
    found: collections.Counter = collections.Counter()
    reach = SPAWN_REACH >> 4
    for cx in range(-reach, reach + 1):
        for cz in range(-reach, reach + 1):
            if (cx * 16 + 8) ** 2 + (cz * 16 + 8) ** 2 > SPAWN_REACH ** 2:
                continue
            chunk = region.chunk(cx, cz)
            found.update({b for section in (chunk or {}).get("sections", [])
                          for b in section.get("biomes", {}).get("palette", [])})
    return dict(found.most_common())


def foreign_biomes(region: Region, area: Area) -> list[str]:
    found = set()
    for cx, cz in area.chunks(step=4):
        chunk = region.chunk(cx, cz)
        for section in (chunk or {}).get("sections", []):
            found.update(b for b in section.get("biomes", {}).get("palette", []) if not b.startswith("minecraft:"))
    return sorted(found)


RICH_SEDIMENT = "packpack_tweaks:rich_sea_sediment"
# Two patches of radius 2 hold about 55 blocks: a wreck with fewer than this has lost most of them.
MIN_RICH_NEAR_WRECK = 30
WRECK_PATCH_REACH = wrecks.PATCH_GAP + 6


def rich_sediment_by_chunk(region: Region, chunks) -> dict[tuple[int, int], int]:
    counts: dict[tuple[int, int], int] = {}
    for cx, cz in chunks:
        chunk = region.chunk(cx, cz)
        found = 0
        for section in (chunk or {}).get("sections", []):
            palette, ids = section_ids(section)
            if RICH_SEDIMENT in palette:
                found += int((ids == palette.index(RICH_SEDIMENT)).sum())
        if found:
            counts[(cx, cz)] = found
    return counts


def rich_near(counts: dict[tuple[int, int], int], x0: int, z0: int, x1: int, z1: int) -> int:
    """Rich sediment in the chunks that a box touches: close enough for a patch beside the box to be counted."""
    return sum(n for (cx, cz), n in counts.items() if x0 >> 4 <= cx <= x1 >> 4 and z0 >> 4 <= cz <= z1 >> 4)


def rich_sediment_failures(counts: dict[tuple[int, int], int], domes: list[dict]) -> list[str]:
    """Each quest wreck has patches of rich sediment around it, and none lie in a dome."""
    failures = []
    for w in wrecks.WRECKS:
        length, _, width = wrecks.size(w)
        found = rich_near(counts, w.x - WRECK_PATCH_REACH, w.z - WRECK_PATCH_REACH,
                          w.x + length + WRECK_PATCH_REACH, w.z + width + WRECK_PATCH_REACH)
        if found < MIN_RICH_NEAR_WRECK:
            failures.append(f"the {w.title} at {w.x}, {w.z} has {found} rich sediment blocks near it, "
                            f"it should have patches (at least {MIN_RICH_NEAR_WRECK})")
    failures += [f"{n} rich sediment blocks in chunk {chunk}, inside the dome at {d['dome']}"
                 for chunk, n in counts.items() for d in domes
                 if d["present"] and in_dome([d], chunk[0] * 16 + 8, chunk[1] * 16 + 8)]
    return failures


def structure_patch_share(scan: worldgen_scan.Scan, counts: dict[tuple[int, int], int]) -> tuple[int, int]:
    """(structures of the patch tag with rich sediment beside them, those structures), for the report."""
    tagged = {s for s in wg.SEDIMENT_PATCH_STRUCTURES}
    mine = [start for start in scan.starts if start.id in tagged]
    with_patch = [start for start in mine if rich_near(
        counts, start.box[0] - 8, start.box[1] - 8, start.box[2] + 8, start.box[3] + 8)]
    return len(with_patch), len(mine)


VENT_CORE = "packpack_tweaks:vent_core"
VENT_ORES = {"cassiterite": 12, "galena": 4, "sphalerite": 2, "pyrite": 2, "diamond": 1, "garnierite": 3}
MIN_VENT_ORE = 30
VENT_CRUST = "packpack_tweaks:sulfur_crust"
# Of a field's crusts, the ones a chimney's flank can lose to the chunk edge or a neighbour's reef.
MIN_VENT_CRUSTS = vent_sites.CRUSTS * 3 // 4
# A field is a real trip from the first dome and from the start: the dome basins' relief ends 432 blocks from their centres.
MIN_VENT_FROM_DOME, MAX_VENT_FROM_FIRST_DOME, MIN_VENT_FROM_START = 520, 1000, 1000
VENT_FLOOR_RING = 40
# Ravines are read through a window of their own, from the bottom of their rock to the plain: the block scan's window
# (Y_MIN, Y_MAX) is for the domes and stops far above a ravine's floor.
RAVINE_Y_MIN = world_layers.VENT_FLOOR_Y - world_layers.SAND_DEPTH
RAVINE_PLANT_HEIGHT = 90
# The ravine window reaches to the plain's highest hills.
RAVINE_TOP_Y = world_layers.SEA_FLOOR_MAX_Y
VENT_PLANTS = {"kelp", "kelp_plant", "seagrass", "tall_seagrass"}
# What the floor of a field is made of, under whatever a reef or kelp puts on it.
VENT_GROUND = {*GROUND, "basalt", "blackstone", "stone", "deepslate", "tuff", "smooth_basalt", "packpack_tweaks:rich_sea_sediment"}


class VentReader:
    """Block names by position, over the region files, one chunk read at a time."""

    def __init__(self, region: Region):
        self.region = region
        self.chunks: dict[tuple[int, int], dict[int, tuple[list[str], np.ndarray]]] = {}

    def sections(self, cx: int, cz: int) -> dict[int, tuple[list[str], np.ndarray]]:
        if (cx, cz) not in self.chunks:
            chunk = self.region.chunk(cx, cz) or {"sections": []}
            self.chunks[cx, cz] = {s["Y"]: section_ids(s) for s in chunk["sections"]}
        return self.chunks[cx, cz]

    def block(self, x: int, y: int, z: int) -> str:
        found = self.sections(x >> 4, z >> 4).get(y >> 4)
        if found is None:
            return "minecraft:air"
        palette, ids = found
        return palette[int(ids[y & 15, z & 15, x & 15])]


def field_floor_y(reader: VentReader, site: tuple[int, int]) -> int:
    """The y of the first water block over the floor on the ring round a field, where the chamber is flat and bare."""
    firsts = []
    for k in range(8):
        x = round(site[0] + VENT_FLOOR_RING * math.cos(k * math.pi / 4))
        z = round(site[1] + VENT_FLOOR_RING * math.sin(k * math.pi / 4))
        y = vent_sites.FLOOR_Y + 12
        while y > RAVINE_Y_MIN and reader.block(x, y, z).removeprefix("minecraft:") not in VENT_GROUND:
            y -= 1
        firsts.append(y + 1)
    return int(np.median(firsts))


FLOATING_STALKS = {"kelp", "kelp_plant"}
NEEDS_GROUND = FLOATING_STALKS | {"seagrass", "tall_seagrass", "sea_pickle"}
Y_SEA = 62


def needs_ground(name: str) -> bool:
    bare = name.removeprefix("minecraft:")
    return bare in NEEDS_GROUND or (bare.endswith(("_coral", "_coral_fan")) and not bare.endswith("_wall_fan"))


def holds_itself(name: str, below: str) -> bool:
    """Whether a plant stands on its own kind: a stalk of kelp on kelp, the top of tall seagrass on its bottom."""
    bare, under = name.removeprefix("minecraft:"), below.removeprefix("minecraft:")
    return (bare in FLOATING_STALKS and under in FLOATING_STALKS) or (bare == "tall_seagrass" and under == "tall_seagrass")


def is_open_water(name: str) -> bool:
    bare = name.removeprefix("minecraft:")
    return bare in {"water", "air", "cave_air", "void_air", "bubble_column"} or needs_ground(name)


def floating_plants(region: Region, centre: tuple[float, float], radius: float, bottom_y: int = -64,
                    top_y: int = Y_SEA) -> list[tuple[int, int, int]]:
    """Plants within radius of a point that stand on nothing: kelp, seagrass, sea pickles and coral fans over water, from
    the sea floor to the surface. A stalk whose base was cleared away leaves the rest of it hanging, so this is how the
    clearing is held to taking whole columns."""
    found = []
    for cx in range(math.floor((centre[0] - radius) / 16), math.floor((centre[0] + radius) / 16) + 1):
        for cz in range(math.floor((centre[1] - radius) / 16), math.floor((centre[1] + radius) / 16) + 1):
            chunk = region.chunk(cx, cz)
            if not chunk:
                continue
            low = bottom_y >> 4
            sections = (top_y >> 4) - low + 1
            names = np.full((16 * sections, 16, 16), "minecraft:water", dtype=object)
            for section in chunk["sections"]:
                if low <= section["Y"] < low + sections:
                    palette, ids = section_ids(section)
                    names[(section["Y"] - low) * 16:(section["Y"] - low + 1) * 16] = np.array(palette, dtype=object)[ids]
            for index in range(1, names.shape[0]):
                y = index + low * 16
                if y > top_y:
                    break
                row, below = names[index], names[index - 1]
                for z, x in zip(*np.nonzero(np.vectorize(needs_ground, otypes=[bool])(row)), strict=True):
                    if is_open_water(below[z, x]) and not holds_itself(row[z, x], below[z, x]):
                        wx, wz = cx * 16 + int(x), cz * 16 + int(z)
                        if math.hypot(wx - centre[0], wz - centre[1]) <= radius:
                            found.append((wx, y, wz))
    return found


def vent_structure_failures(starts: list[worldgen_scan.Start], sites: list[tuple[int, int]]) -> list[str]:
    """Structures whose pieces reach into a vent field's chamber: they cut through the chimneys and the ore."""
    failures = []
    for start in starts:
        x1, z1, x2, z2 = start.box
        for sx, sz in sites:
            gap = math.hypot(min(max(sx, x1), x2 + 1) - sx, min(max(sz, z1), z2 + 1) - sz)
            if gap <= vent_sites.RIM_RADIUS:
                failures.append(f"{start.id} started at chunk {start.chunk} and reaches {gap:.0f} blocks from the vent field at {(sx, sz)}")
    return failures


RAVINE_ROCK = {"stone", "basalt", "deepslate", "tuff", "ochre_froglight", "pearlescent_froglight", "verdant_froglight", "magma_block", "blackstone", "smooth_basalt", "polished_blackstone",
              "andesite", "diorite", "granite"}
RAVINE_OPEN = {"water", "air", "cave_air", "void_air", "bubble_column", "glow_lichen"}
LOOSE_GROUND = {"sand", "gravel", "red_sand", "clay"}
# The columns of a ravine's floor, wall and rock: the profile has taken at least this much off the plain.
RAVINE_COLUMN = 0.997
# Vanilla lays patches of gravel on the sea floor, ravine floors included; a ravine of sand would be the generator's fault.
MAX_RAVINE_SOFT_SHARE = 0.02
# A hollow in the top blocks of a column is vanilla's own surface (a spring, a pocket where a feature stood), not a hole in the rock.
RAVINE_SURFACE_SKIN = 3
# Single blocks of water or loose gravel that vanilla's surface features leave in the rock near a rim, a handful per area
# and different with every seed; a ravine with a real hole or an overhang has thousands.
MAX_RAVINE_STRAYS = 20
# A column's surface may differ this much from the arithmetic's: the plain it is carved from is estimated from its far side.
RAVINE_FLOOR_TOLERANCE = 1
RAVINE_WALL_TOLERANCE = 9
# A ravine's sampled cross sections, in steps along its path, and how far either side of the path they reach.
RAVINE_SAMPLES = 40
RAVINE_REACH = world_layers.RAVINE_RIM_MAX + 30
MIN_RAVINE_FLOOR_WIDTH = 2 * world_layers.RAVINE_FLOOR_HALF - 2
RAVINE_TOP_WIDTH = (2 * world_layers.RAVINE_RIM_MIN - 14, 2 * world_layers.RAVINE_RIM_MAX)
# Where a ravine's wall is within this of the plain beside it, its top.
RAVINE_TOP_BELOW_PLAIN = 3
# The plain beside a ravine is read this far past its rim, on either side, since the plain itself slopes.
RAVINE_PLAIN_GAP = 4
# The wall is compared with the arithmetic only where the plain on both sides is level to this much: a carve scales with the
# plain it is cut from, which the region files do not tell where the plain climbs across the ravine.
RAVINE_LEVEL_PLAIN = 6


# What the drowned city's highways are topped with: one that meets a ravine crosses it as a bridge, with open water under it.
BRIDGE_TOP = {"smooth_stone_slab", "cobblestone_wall", "smooth_quartz"}


def is_ravine_open(name: str) -> bool:
    """Whether a block is no part of the ravine's rock: water, plants, and the tubes that cross the ravines at the plain's height."""
    return (name in RAVINE_OPEN or needs_ground(name) or name.startswith(("packpack_tweaks:", "hybrid_aquatic:"))
            and name != "hybrid_aquatic:oyster_block")


def ravine_chunks(area: Area) -> list[tuple[int, int]]:
    """The chunks of the test area a chamber or a ravine reaches into."""
    return [(cx, cz) for cx, cz in area.chunks() if world_layers.ravine_edge_distance(cx * 16 + 8, cz * 16 + 8) <= 12]


def chunk_names(chunk: dict, bottom_y: int, top_y: int) -> np.ndarray:
    """The block names of a chunk from bottom_y up to top_y (exclusive) as [y][z][x], air where a section is missing."""
    names = np.full((top_y - bottom_y, 16, 16), "air", dtype=object)
    for section in chunk["sections"]:
        base = section["Y"] * 16
        if base + 16 <= bottom_y or base >= top_y:
            continue
        palette, ids = section_ids(section)
        bare = np.array([b.split("[", 1)[0].removeprefix("minecraft:") for b in palette], dtype=object)[ids]
        low, high = max(base, bottom_y), min(base + 16, top_y)
        names[low - bottom_y:high - bottom_y] = bare[low - base:high - base]
    return names


def ravine_columns(region: Region, area: Area) -> dict[str, object]:
    """What the ravines' rock is made of and whether it holds together: per column in a ravine, the surface block, the
    holes under it, loose ground with nothing under it, and the plants growing over it."""
    stats: dict[str, object] = {"columns": 0, "soft_surface": collections.Counter(), "holes": 0, "floating_ground": 0, "plants": 0,
                                "first_hole": None}
    top_y = RAVINE_TOP_Y
    for cx, cz in ravine_chunks(area):
        chunk = region.chunk(cx, cz)
        if not chunk:
            continue
        names = chunk_names(chunk, RAVINE_Y_MIN, top_y)
        open_mask = np.vectorize(is_ravine_open, otypes=[bool])(names)
        loose = np.vectorize(lambda n: n in LOOSE_GROUND, otypes=[bool])(names)
        for z in range(16):
            for x in range(16):
                wx, wz = cx * 16 + x, cz * 16 + z
                surface_y = None
                column = ~open_mask[:, z, x]
                if column.any():
                    surface_y = int(len(column) - 1 - column[::-1].argmax()) + RAVINE_Y_MIN
                if world_layers.ravine_profile(wx, wz) >= RAVINE_COLUMN or surface_y is None:
                    continue
                stats["columns"] += 1
                top = surface_y - RAVINE_Y_MIN
                name = names[top, z, x]
                if name not in RAVINE_ROCK and not name.startswith(("gtceu:", "packpack_tweaks:")):
                    stats["soft_surface"][name] += 1
                tube = any(n.startswith("packpack_tweaks:") for n in names[:top + 1, z, x])
                holes = 0 if tube or name in BRIDGE_TOP else int(open_mask[:max(top - RAVINE_SURFACE_SKIN, 0), z, x].sum())
                if holes and not stats["holes"]:
                    stats["first_hole"] = [wx, int(np.nonzero(open_mask[:top, z, x])[0][0]) + RAVINE_Y_MIN, wz]
                stats["holes"] += holes
                over_open = loose[1:top + 1, z, x] & open_mask[:top, z, x]
                stats["floating_ground"] += 0 if tube else int(over_open.sum())
                stats["plants"] += int(np.vectorize(needs_ground, otypes=[bool])(names[top + 1:, z, x]).sum())
    return stats


def ravine_sections(region: Region, area: Area) -> list[dict]:
    """Across each ravine of the area, at steps along its path: how wide its floor is, how wide it is where its wall meets
    the plain, and how far the world's wall is from the arithmetic's."""
    cells = [cell for cell in world_layers.ravine_cells(*area.bounds) if world_layers.ravine_target(*cell) is not None]
    min_x, min_z, max_x, max_z = area.bounds
    found = []
    for cell in cells:
        path = world_layers.ravine_path(*cell, steps=400)
        ends = [world_layers.vent_site(*cell), world_layers.vent_site(*world_layers.ravine_target(*cell))]
        if not all(min_x <= x <= max_x and min_z <= z <= max_z for x, z in ends):
            continue
        for k in range(1, RAVINE_SAMPLES):
            index = round(len(path) * k / RAVINE_SAMPLES)
            index = min(max(index, 1), len(path) - 2)
            x, z = path[index]
            tx, tz = path[index + 1][0] - path[index - 1][0], path[index + 1][1] - path[index - 1][1]
            norm = math.hypot(tx, tz)
            nx, nz = -tz / norm, tx / norm
            if min(math.hypot(x - ex, z - ez) for ex, ez in ends) <= world_layers.VENT_RIM_RADIUS + 4:
                continue
            tops = {}
            for off in range(-RAVINE_REACH, RAVINE_REACH + 1):
                column = (round(x + nx * off), round(z + nz * off))
                top = column_top(region, *column)
                if top is not None:
                    tops[off] = top
            if len(tops) < 2 * RAVINE_REACH:
                continue
            inside = [o for o in tops if world_layers.ravine_profile(round(x + nx * o), round(z + nz * o)) < 1.0]
            if not inside:
                continue
            sides = (min(inside), max(inside))
            plains = [float(np.median([tops[o] for o in tops if RAVINE_PLAIN_GAP <= (side - o if o < 0 else o - side) <= RAVINE_PLAIN_GAP + 8]))
                      for side in sides]
            floor_cols = [o for o in tops if tops[o] <= world_layers.VENT_FLOOR_Y]
            floor_width = (max(floor_cols) - min(floor_cols) + 1) if floor_cols else 0
            high = [o for o in tops if tops[o] < min(plains) - RAVINE_TOP_BELOW_PLAIN and sides[0] - RAVINE_PLAIN_GAP < o < sides[1] + RAVINE_PLAIN_GAP]
            top_width = (max(high) - min(high) + 1) if high else 0
            worst = 0
            level = abs(plains[0] - plains[1]) <= RAVINE_LEVEL_PLAIN
            footprint = [o for o in tops if sides[0] - RAVINE_PLAIN_GAP < o < sides[1] + RAVINE_PLAIN_GAP] if level else []
            for off in footprint:
                top = tops[off]
                column = (round(x + nx * off), round(z + nz * off))
                side_plain = plains[0] if off < 0 else plains[1]
                expected = world_layers.ravine_floor_y(side_plain + 1, *column) - 1
                worst = max(worst, abs(top - expected))
            found.append({"at": [round(x), round(z)], "floor_width": floor_width, "top_width": top_width,
                          "deepest": min(tops.values()), "worst_error": int(worst)})
    return found


def column_top(region: Region, x: int, z: int) -> int | None:
    """The y of a column's highest block that is not water, air or a plant, in the ravine window."""
    chunk = region.chunk(x >> 4, z >> 4)
    if not chunk:
        return None
    names = chunk_names(chunk, RAVINE_Y_MIN, RAVINE_TOP_Y)[:, z & 15, x & 15]
    solid = [i for i, n in enumerate(names) if not is_ravine_open(n)]
    return solid[-1] + RAVINE_Y_MIN if solid else None


def ravine_structure_failures(starts: list[worldgen_scan.Start]) -> list[str]:
    """Structures with a piece in a ravine or over its wall, or within the clearance the generator keeps."""
    failures = []
    for start in starts:
        x1, z1, x2, z2 = start.box
        nearest = min(world_layers.ravine_edge_distance(x, z) for x in [*range(x1, x2 + 1, 8), x2] for z in [*range(z1, z2 + 1, 8), z2])
        if nearest <= 0:
            failures.append(f"{start.id} started at chunk {start.chunk} has a piece over a ravine or a chamber ({nearest:.0f} blocks from its rim)")
    return failures


def check_ravines(region: Region, area: Area, starts: list[worldgen_scan.Start]) -> dict:
    """The ravines of the test area: floors at the depth the bands are built for, 32 wide and flat, a wall of rock that is
    60 to 90 across at the top and as steep as the arithmetic says, no sand or gravel in it, nothing hanging, no hole in
    the rock under it and no plant growing in it, and no structure over it."""
    columns = ravine_columns(region, area)
    sections = ravine_sections(region, area)
    problems = []
    if not sections:
        problems.append("no ravine lies whole in the test area")
    soft = sum(n for name, n in columns["soft_surface"].items() if name in LOOSE_GROUND)
    if soft > MAX_RAVINE_SOFT_SHARE * max(columns["columns"], 1):
        problems.append(f"{soft} of {columns['columns']} ravine columns have sand, gravel or clay on top, at most {MAX_RAVINE_SOFT_SHARE:.0%} expected: "
                        f"{dict(columns['soft_surface'].most_common(4))}")
    if columns["holes"] > MAX_RAVINE_STRAYS:
        problems.append(f"{columns['holes']} blocks of water or air in the rock under the ravine's walls and floor, the first at {columns['first_hole']}")
    if columns["floating_ground"] > MAX_RAVINE_STRAYS:
        problems.append(f"{columns['floating_ground']} sand or gravel blocks hang over water in the ravines")
    if columns["plants"]:
        problems.append(f"{columns['plants']} kelp, seagrass or coral blocks grow in the ravines")
    for section in sections:
        where = f"at {tuple(section['at'])}"
        if section["deepest"] != world_layers.VENT_FLOOR_Y - 1:
            problems.append(f"the floor {where} is at y {section['deepest'] + 1}, it should be at {world_layers.VENT_FLOOR_Y}")
        if section["floor_width"] < MIN_RAVINE_FLOOR_WIDTH:
            problems.append(f"the floor {where} is {section['floor_width']} wide, at least {MIN_RAVINE_FLOOR_WIDTH} expected")
        if not RAVINE_TOP_WIDTH[0] <= section["top_width"] <= RAVINE_TOP_WIDTH[1]:
            problems.append(f"the ravine {where} is {section['top_width']} wide at its top, {RAVINE_TOP_WIDTH[0]} to {RAVINE_TOP_WIDTH[1]} expected")
        if section["worst_error"] > RAVINE_WALL_TOLERANCE:
            problems.append(f"the wall {where} is {section['worst_error']} blocks off the arithmetic's profile, at most {RAVINE_WALL_TOLERANCE} expected")
    problems += ravine_structure_failures(starts)
    widths = [s["top_width"] for s in sections]
    return {"sections": len(sections), "columns": columns["columns"], "top_width": [min(widths), max(widths)] if widths else None,
            "floor_width": [min(s["floor_width"] for s in sections), max(s["floor_width"] for s in sections)] if sections else None,
            "deepest_y": min((s["deepest"] for s in sections), default=None), "problems": problems}


def check_vent(region: Region, site: tuple[int, int], domes: list[tuple[int, int]]) -> dict:
    """One vent field: the chamber's floor at the depth the suit tiers are built for, the core on the central chimney, the
    ore it holds by kind (GregTech's basalt variants), and how far it lies from the start and the domes."""
    reader = VentReader(region)
    ores: collections.Counter = collections.Counter()
    radius = vent_sites.FIELD_RADIUS + 6
    ore_outside = 0
    crusts = 0
    plants = 0
    for x in range(site[0] - radius, site[0] + radius + 1):
        for z in range(site[1] - radius, site[1] + radius + 1):
            if math.hypot(x - site[0], z - site[1]) > radius:
                continue
            for y in range(vent_sites.FLOOR_Y - 6, vent_sites.FLOOR_Y + vent_sites.CENTRAL_HEIGHT + 1):
                name = reader.block(x, y, z)
                if name.removeprefix("minecraft:") in VENT_PLANTS and math.hypot(x - site[0], z - site[1]) <= vent_sites.FIELD_RADIUS:
                    plants += 1
                crusts += name == VENT_CRUST
                if is_ore_block(name):
                    kind = name.split(":", 1)[1].removeprefix("basalt_").removesuffix("_ore")
                    ores[kind] += 1
                    ore_outside += math.hypot(x - site[0], z - site[1]) > vent_sites.FIELD_RADIUS
    core_y = vent_sites.FLOOR_Y - 1 + vent_sites.CENTRAL_HEIGHT
    floor = field_floor_y(reader, site)
    dome_gap = min((math.hypot(site[0] - dx, site[1] - dz) for dx, dz in domes), default=math.inf)
    first_dome = math.hypot(site[0] - FIRST_SLOT[0], site[1] - FIRST_SLOT[1])
    from_start = math.hypot(*site)
    depth = eye_depth_m(floor)
    problems = []
    if reader.block(site[0], core_y, site[1]) != VENT_CORE:
        problems.append(f"no vent core at {site[0]}, {core_y}, {site[1]}: {reader.block(site[0], core_y, site[1])}")
    if abs(floor - vent_sites.FLOOR_Y) > 1:
        problems.append(f"the chamber's floor is at {floor}, it should be at {vent_sites.FLOOR_Y}")
    if not suit_depth_metres() < depth < steel_suit_depth_metres():
        problems.append(f"the floor is {depth:.0f} m down at the eyes, it should be past the copper suit's {suit_depth_metres()} m "
                        f"and inside the steel suit's {steel_suit_depth_metres()} m")
    problems += [f"{ores[kind]} {kind} ore blocks, at least {least} expected" for kind, least in VENT_ORES.items() if ores[kind] < least]
    if sum(ores.values()) < MIN_VENT_ORE:
        problems.append(f"{sum(ores.values())} ore blocks in all, at least {MIN_VENT_ORE} expected")
    if ore_outside:
        problems.append(f"{ore_outside} ore blocks beyond the field's radius")
    if crusts < MIN_VENT_CRUSTS:
        problems.append(f"{crusts} sulfur crusts, at least {MIN_VENT_CRUSTS} of the field's {vent_sites.CRUSTS} expected")
    if plants:
        problems.append(f"{plants} kelp or seagrass blocks on the field's bare floor")
    hanging = floating_plants(region, site, VENT_REACH, vent_sites.FLOOR_Y - 16, vent_sites.FLOOR_Y + RAVINE_PLANT_HEIGHT)
    if hanging:
        problems.append(f"{len(hanging)} kelp, seagrass or coral blocks stand on nothing round the field, the first at {hanging[0]}")
    if dome_gap < MIN_VENT_FROM_DOME:
        problems.append(f"{dome_gap:.0f} blocks from a dome, at least {MIN_VENT_FROM_DOME} expected")
    if from_start < MIN_VENT_FROM_START:
        problems.append(f"{from_start:.0f} blocks from the start, at least {MIN_VENT_FROM_START} expected")
    return {"site": list(site), "floor_y": floor, "depth_m": round(depth, 1), "ores": dict(ores), "sulfur_crusts": crusts, "core": reader.block(site[0], core_y, site[1]) == VENT_CORE,
            "from_start": round(from_start), "from_first_dome": round(first_dome), "nearest_dome": round(dome_gap), "problems": problems}


def suit_depth_metres() -> int:
    return wg.suit_depth_metres()


def steel_suit_depth_metres() -> int:
    return wg.steel_suit_depth_metres()


def in_dome(domes: list[dict], x: float, z: float, margin: float = 0.0) -> bool:
    return any(d["present"] and np.hypot(x - d["centre"][0], z - d["centre"][1]) <= d["radius"] + margin for d in domes)


def structure_failures(scan: worldgen_scan.Scan, domes: list[dict]) -> list[str]:
    """Structures whose pieces reach into a dome: they pass through its glass and put their chests in its streets."""
    return [f"{start.id} started at chunk {start.chunk} and reaches into the dome at {d['dome']}"
            for start in scan.starts for d in domes
            if d["present"] and worldgen_scan.start_overlaps_dome(start, tuple(d["centre"]), d["radius"])]


def integrity_failures(region: Region, domes: list[dict]) -> list[str]:
    """Structures reaching into the dome grid's corridors, air left inside structures, and block entities under the wrong block.
    Every chunk in the files is read, of any generation status: the chunks Chunky leaves around the test area, only as
    far as the light step, hold as many stale entities as the finished ones."""
    chunks = region.present_chunks()
    starts, stale = worldgen_integrity.scan(region, chunks)
    failures = worldgen_integrity.tube_crossings(starts)
    air = worldgen_integrity.structure_air(region, starts, domes)
    if sum(air.values()) > MAX_STRUCTURE_AIR:
        failures.append(f"{sum(air.values())} air blocks at or below sea level inside structures, outside the tubes and "
                        f"domes: {dict(air.most_common(5))}")
    if stale:
        failures.append(f"{len(stale)} block entities sit under a block that cannot hold them, the first: {stale[0]}")
    return failures


def leaky_containers(scan: worldgen_scan.Scan, domes: list[dict], sources: salvage.DataSources) -> int:
    """Containers outside the domes, and not the wrecks' own, whose table can give out the early tier."""
    leaky = {table for table in scan.containers if not table.startswith("packpack:")
             and (loot := sources.read(salvage.table_file(table))) and salvage.early_tier_items(loot)}
    return sum(1 for table, x, _, z in scan.sites if table in leaky and not in_dome(domes, x, z))


def loot_failures(scan: worldgen_scan.Scan, domes: list[dict], sources: salvage.DataSources) -> list[str]:
    """Containers whose loot table can give out what chapter 1 is built to withhold.

    The wrecks near spawn and the domes hand out metal on purpose (`packpack:` tables), and a dome holds
    whatever its villages and buildings do, except GregTech's tiers, which come from nowhere before chapter 2.
    Everything else, the ruins and wrecks of the open sea, may only hold salvage."""
    failures = []
    for table in sorted(scan.containers):
        loot = sources.read(salvage.table_file(table))
        if loot is None:
            failures.append(f"{scan.containers[table]} containers use {table}, which no mod or datapack has")
            continue
        items = salvage.early_tier_items(loot)
        if not items or table.startswith("packpack:"):
            continue
        sites = [site for site in scan.sites if site[0] == table]
        outside = [site for site in sites if not in_dome(domes, site[1], site[3])]
        gregtech = sorted(item for item in items if item.startswith("gtceu:"))
        if gregtech:
            failures.append(f"{len(sites)} containers use {table}, which can give out GregTech's {gregtech[:3]}")
        elif outside:
            failures.append(f"{len(outside)} containers outside the domes use {table}, which can give out "
                            f"{sorted(items)[:4]}, the first at {outside[0][1:]}")
    return failures


def gregtech_flag(config: str, field: str) -> bool:
    """A true or false setting of config/gtceu.yaml by its dotted name, on (GregTech's default) when it is not there."""
    section, key = field.split(".", 1)
    body = re.search(rf"(?m)^{section}:\n((?:[ \t]+.*\n|\n)*)", config)
    found = re.search(rf"(?m)^[ \t]+{key}:\s*(true|false)\b", body.group(1)) if body else None
    return found is None or found.group(1) == "true"


def gregtech_failures(scan: worldgen_scan.Scan, sources: salvage.DataSources, config: str) -> list[str]:
    """Containers whose table GregTech adds steel and more to when it rolls (a loot modifier, so the table itself
    looks clean), while the setting that switches that off is on."""
    failures = []
    for name in sorted(sources.index):
        if not name.startswith("data/gtceu/loot_modifiers/chests/"):
            continue
        conditions = {c["condition"]: c for c in (sources.read(name) or {}).get("conditions", [])}
        table = conditions.get("neoforge:loot_table_id", {}).get("loot_table_id")
        field = conditions.get("gtceu:config_value", {}).get("config_field")
        if table in scan.containers and field and gregtech_flag(config, field):
            failures.append(f"{scan.containers[table]} containers use {table}, and GregTech adds its tiers to it "
                            f"while {field} is on in config/gtceu.yaml")
    return failures


def fishing_failures(sources: salvage.DataSources) -> list[str]:
    """Early tier items a fishing line can bring up, directly or in a crate it hands over: no container holds them,
    so the scan of the world cannot see them."""
    found = salvage.reachable_early_tier(sources, salvage.fishing_roots(sources))
    return [f"fishing can give out {item}: {' -> '.join(chain)}" for item, chain in sorted(found.items())]


def log_failures(sources: salvage.DataSources) -> list[str]:
    """Logs that fishing can bring up or that a table of the open sea can hold, as the game loads them: the pack has no
    trees, so wood comes from driftwood only."""
    found = salvage.reachable_logs(sources, salvage.fishing_roots(sources))
    failures = [f"fishing can give out {item}: {' -> '.join(chain)}" for item, chain in sorted(found.items())]
    for file in sources.loot_table_files():
        table_id = salvage.table_id(file)
        logs = salvage.log_items(sources.read(file)) if wg.is_salvaged_table(table_id) else set()
        failures += [f"{table_id} can give out {item}" for item in sorted(logs)]
    return failures


def sapling_failures(sources: salvage.DataSources) -> list[str]:
    """Saplings and propagules in a table of the open sea, as the game loads it, may only come one at a time and rarely."""
    failures = []
    for file in sources.loot_table_files():
        table_id = salvage.table_id(file)
        if wg.is_salvaged_table(table_id):
            failures += [f"{table_id}: {problem}" for problem in salvage.sapling_problems(sources.read(file))]
    return failures


def in_vent_field(cx: int, cz: int) -> bool:
    """Whether a chunk lies within reach of a vent field's ore, whichever field it is of."""
    x, z = cx * 16 + 8, cz * 16 + 8
    return any(math.hypot(x - sx, z - sz) <= vent_sites.FIELD_RADIUS + 12 for sx, sz in vent_sites.sites(x - 64, z - 64, x + 64, z + 64))


def vent_free_ores(scan: worldgen_scan.Scan) -> collections.Counter:
    """The ore blocks the scan found in chunks that no vent field reaches."""
    bare: collections.Counter = collections.Counter()
    for chunk, ores in scan.ore_chunks.items():
        if not in_vent_field(*chunk):
            bare.update(ores)
    return bare


def leak_failures(scan: worldgen_scan.Scan, domes: list[dict], sources: salvage.DataSources,
                  gregtech_config: str = "") -> list[str]:
    failures = [*gregtech_failures(scan, sources, gregtech_config), *fishing_failures(sources),
                *log_failures(sources), *sapling_failures(sources)]
    bare = vent_free_ores(scan)
    if bare:
        failures.append(f"{sum(bare.values())} ore blocks were generated outside the vent fields, the only ore in this world is theirs: "
                        f"{dict(bare.most_common(5))}")
    return [*failures, *structure_failures(scan, domes), *loot_failures(scan, domes, sources)]


def hybrid_aquatic_report(sources: salvage.DataSources, scan: worldgen_scan.Scan) -> dict:
    """How many of Hybrid Aquatic's feature modifiers can place anything in this world. Only reported: most of them
    target its own biomes or the tags that hold them, and those biomes are off in this pack."""
    prefix = "data/hybrid_aquatic/neoforge/biome_modifier/"
    present = set(scan.biomes)

    def biomes_of(tag: str, seen=frozenset()) -> set[str]:
        namespace, path = tag.removeprefix("#").split(":", 1)
        found = sources.read(f"data/{namespace}/tags/worldgen/biome/{path}.json")
        result = set()
        for value in (found or {}).get("values", []):
            value = value if isinstance(value, str) else value["id"]
            if value.startswith("#") and value not in seen:
                result |= biomes_of(value, seen | {tag})
            elif not value.startswith("#"):
                result.add(value)
        return result

    total = reaching = 0
    for name in sources.index:
        if not name.startswith(prefix):
            continue
        modifier = sources.read(name)
        if modifier["type"] != "neoforge:add_features":
            continue
        total += 1
        targets = modifier["biomes"]
        targets = biomes_of(targets) if isinstance(targets, str) and targets.startswith("#") else set(
            [targets] if isinstance(targets, str) else targets)
        reaching += bool(targets & present)
    return {"feature_modifiers": total, "reaching_a_biome_here": reaching, "never_place": total - reaching,
            "block_kinds_placed": len(scan.mod_blocks)}


def wreck_failures(blocks) -> list[str]:
    """Every quest wreck lies whole on the sea floor as it is: each column of its template at one height, the columns
    that reach the floor standing on ground, and the barrel with open water over it. A wreck that was never placed
    passes every other check, and the pack's own built flag is what is under test."""
    def name(x, y, z):
        state = blocks.state(x, y, z)
        return None if state is None else state.name

    failures = []
    for wreck in wrecks.WRECKS:
        found = wrecks.find(wreck, name, terrain.is_soft, WRECK_BARRELS, WRECK_SEARCH)
        if found.barrel is None:
            x, _, z = wrecks.barrel_cell(wreck)
            failures.append(f"the {wreck.title} has no loot barrel at x {wreck.x + x}, z {wreck.z + z}")
        elif found.barrel_buried:
            failures.append(f"the {wreck.title}'s barrel at {found.barrel} is buried")
        if found.missing:
            failures.append(f"the {wreck.title} lacks {len(found.missing)} of its {len(wrecks.blocks(wreck))} blocks, "
                            f"the first at {found.missing[0]}")
        if found.floating:
            failures.append(f"{len(found.floating)} columns of the {wreck.title} stand over water, the first at "
                            f"{found.floating[0]}")
    return failures


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--java", default="java", help="Java 21 for the server")
    parser.add_argument("--skip-generation", action="store_true", help="check the world that is already there")
    parser.add_argument("--seed", help="generate with this seed instead of the boot test's")
    parser.add_argument("--slots", type=int, choices=range(2, 9), metavar="N",
                        help="check a square of N by N dome slots instead of the first two side by side")
    args = parser.parse_args()
    area = Area(args.slots, args.slots) if args.slots else Area()
    speed, failed = None, []
    if not args.skip_generation:
        boot_server.refuse_shared_install(boot_server.SERVER)
        if args.seed:
            use_seed(args.seed)
        speed, failed = pregenerate(args.java, area)
    region = Region(boot_server.SERVER / "world" / "region")
    domes = [check_dome(region, gx, gz) for gx, gz in area.domes]
    for d in domes:
        if d["present"]:
            d["basin"] = check_basin(region, d)
            d["problems"].extend(d["basin"]["problems"])
            d["ice"] = ice_in_dome(region, d)
            if d["ice"] > MAX_ICE_IN_DOME:
                d["problems"].append(f"{d['ice']} blocks of ice or snow inside the glass")
            stray = stray_air(d)
            d["air_outside"] = len(d["air_outside"])
            if stray:
                d["problems"].append(f"{len(stray)} air blocks outside the shell are not inside the airlock's pier, the first at {stray[0]}")
            d["sealed"] = check_sealed(region, d)
            if d["sealed"]["breaches"]:
                d["problems"].append(f"{d['sealed']['breaches']} cells of the dome's air are reached from the sea "
                                     f"through blocks a player can break, the first {d['sealed']['first']}")
    biomes = foreign_biomes(region, area)
    at_start = start_biomes(region)
    floating = floating_blocks(region)
    loose = loose_over_water(region)
    holes = holes_in_bedrock(region, area)
    hollows = hollows_under_floor(region, area)
    scan = worldgen_scan.scan_chunks(region, area.chunks())
    sources = salvage.DataSources(boot_server.SERVER, boot_server.SERVER / "datapacks" / "pack-pack-worldgen")
    gregtech_config = (boot_server.SERVER / "config" / "gtceu.yaml").read_text(encoding="utf-8")
    leaks = leak_failures(scan, domes, sources, gregtech_config)
    broken_wrecks = wreck_failures(census.WorldBlocks(boot_server.SERVER / "world" / "region"))
    integrity = integrity_failures(region, domes)
    rich = rich_sediment_by_chunk(region, area.chunks())
    vents = [check_vent(region, site, [tuple(d["centre"]) for d in domes if d["present"]])
             for site in area.vents]
    ravines = check_ravines(region, area, scan.starts)
    patched, patchable = structure_patch_share(scan, rich)
    share, commonest = scan.biome_monoculture()
    hybrid = hybrid_aquatic_report(sources, scan)
    report = {"domes": domes, "foreign_biomes": biomes, "start_biomes": at_start, "floating_blocks": floating, "loose_over_water": loose,
              "holes_in_bedrock": sum(holes.values()), "hollows_under_floor": sum(hollows.values()),
              "scan": {"chunks": scan.chunks, "loot_tables": dict(scan.containers.most_common()),
                       "ores": dict(scan.ores), "structure_starts": len(scan.starts),
                       "rich_sediment_blocks": sum(rich.values()), "vents": vents, "ravines": ravines,
                       "structures_with_rich_sediment": [patched, patchable], "biome_monoculture": round(share, 3), "commonest_biome": commonest,
                       "biomes": dict(scan.biomes.most_common()), "hybrid_aquatic": hybrid},
              "chunks_per_second": round(speed, 1) if speed else None}
    (boot_server.RUN / "worldgen-report.json").write_text(json.dumps(report, indent=2) + "\n")

    failures = [f"dome at {d['dome']}: {p}" for d in domes for p in d.get("problems", [])]
    if failed:
        failures.append(f"{len(failed)} chunks failed to generate, the first: {failed[0]}")
    expected_chunks = sum(1 for _ in area.chunks())
    if scan.chunks < expected_chunks:
        failures.append(f"only {scan.chunks} of the test area's {expected_chunks} chunks are in the world")
    if not any(d["present"] for d in domes):
        failures.append("no domes generated in the test area")
    if biomes:
        failures.append(f"biomes from mods in the ocean, Lost Cities skips them: {biomes}")
    if not at_start:
        failures.append(f"no chunks within {SPAWN_REACH} blocks of the start are in the world")
    if frozen := [b for b in at_start if b in FROZEN_BIOMES]:
        failures.append(f"the start is in a frozen ocean ({frozen} within {SPAWN_REACH} blocks), the tweaks mod's StartBiome should thaw it")
    if floating > MAX_FLOATING:
        failures.append(f"{floating} blocks float in the water between the domes")
    if holes:
        failures.append(f"{sum(holes.values())} blocks of the bottom layer are not bedrock, sand there falls out of the "
                        f"world (chunks {sorted(holes)})")
    if hollows:
        failures.append(f"{sum(hollows.values())} blocks of air, water or void in the rock under the sea floor, down to the "
                        f"world's bottom (chunks {sorted(hollows)[:5]})")
    if loose > MAX_LOOSE_OVER_WATER:
        failures.append(f"{loose} sand or gravel blocks rest on water between the domes, they will fall")
    failures.extend(leaks)
    failures.extend(broken_wrecks)
    failures.extend(integrity)
    failures.extend(rich_sediment_failures(rich, domes))
    if not vents:
        failures.append("no vent field in the test area")
    failures.extend(f"vent field at {v['site']}: {p}" for v in vents for p in v["problems"])
    failures.extend(vent_structure_failures(scan.starts, area.vents))
    failures.extend(f"ravine: {p}" for p in ravines["problems"])
    for d in domes:
        state = "absent" if not d["present"] else (
            f"radius {d['radius']}, shell missing {d['shell_missing']:.1%}, air outside {d['air_outside']}, "
            f"leaks {d['leaks']}, water under floor {d['water_under_floor']}")
        print(f"[worldgen] dome {d['dome']}: {state}")
        if basin := d.get("basin"):
            pier = basin.get("pier") or {}
            print(f"[worldgen] airlock of {d['dome']}: door {basin.get('door')}, {pier.get('door_over_floor')} blocks over the "
                  f"floor at the pier's foot ({pier.get('foot_depth_m')} m down), the start sub docks level with it "
                  f"{pier.get('berth_gap')} blocks out, pier cells off the blueprint {pier.get('wrong')}")
            print(f"[worldgen] basin of {d['dome']}: airlock {basin.get('airlock_depth_m')} m down, platform "
                  f"{basin.get('platform')} level and {basin.get('open_water')} open, bottom {basin.get('bottom_depth_m')} m down, a walker stops "
                  f"{basin.get('exposed_walk')} blocks from the door, rim walkable {basin.get('rim_walkable')}, "
                  f"biggest step {basin.get('max_step')}, breaches {d['sealed']['breaches']}")
    print(f"[worldgen] biomes within {SPAWN_REACH} blocks of the start, by chunks holding them: {at_start}")
    print(f"[worldgen] floating blocks between the domes: {floating}, loose ground over water: {loose}, "
          f"holes in the bedrock: {sum(holes.values())}")
    print(f"[worldgen] scanned {scan.chunks} chunks: {sum(scan.containers.values())} containers using "
          f"{len(scan.containers)} loot tables, {sum(scan.ores.values())} ore blocks, {len(scan.starts)} structure starts")
    print(f"[worldgen] quest wrecks: {len(wrecks.WRECKS) - len(broken_wrecks)} of {len(wrecks.WRECKS)} complete")
    print(f"[worldgen] early tier: {leaky_containers(scan, domes, sources)} containers outside the domes can give out "
          f"metal, diamonds, a trident or TNT, {len(structure_failures(scan, domes))} structures reach into a dome")
    print(f"[worldgen] structures: {len(integrity)} problems")
    for v in vents:
        print(f"[worldgen] vent field {v['site']}: floor {v['depth_m']} m down at the eyes (suit {suit_depth_metres()} m, steel {steel_suit_depth_metres()} m), "
              f"core {v['core']}, ore {v['ores']}, {v['from_start']} blocks from the start, {v['from_first_dome']} from the first dome, "
              f"{v['nearest_dome']} from the nearest dome")
    print(f"[worldgen] ravines: {ravines['sections']} cross sections over {ravines['columns']} columns, floor {ravines['floor_width']} wide "
          f"at y {world_layers.VENT_FLOOR_Y}, {ravines['top_width']} wide at the top, {len(ravines['problems'])} problems")
    print(f"[worldgen] rich sediment: {sum(rich.values())} blocks, {patched} of {patchable} wrecks and ruins have a patch beside them")
    print(f"[worldgen] biome monoculture: {share:.1%} of the sampled sea floor is {commonest}, "
          f"{len(scan.biomes)} biomes in all")
    print(f"[worldgen] Hybrid Aquatic: {hybrid['reaching_a_biome_here']} of {hybrid['feature_modifiers']} feature "
          f"modifiers reach a biome here, {hybrid['block_kinds_placed']} of its block kinds were placed (report only)")
    if speed:
        print(f"[worldgen] generation: {speed:.0f} chunks a second")
    for failure in failures:
        print(f"[worldgen] FAIL: {failure}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
