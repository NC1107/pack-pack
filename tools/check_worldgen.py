#!/usr/bin/env python3
"""Generate a patch of the ocean world and check the domes in it.

Runs the server installed by boot_server.py with Chunky, pre-generates a rectangle of dome slots (two side by side by
default) holding domes on the patched Lost Cities' 1024 block grid, then reads the region files and checks every dome: the glass
shell is complete, no air touches the water (in the dome or in the tunnels out of it), there is no
other air in the water outside it, nothing floats in the drowned city between the domes, and the ground outside the rim is level with the ground inside. It also fails if a mod's biome shows up, since Lost Cities does not
build in those (that is how domes lost their glass before).

Chunks of any generation status are then read for what generation can leave around the tubes and structures (see
worldgen_integrity.py): a structure a tube cuts through, air left inside a structure, and block entities whose block was
overwritten.

The same patch is then read for what chapter 1's scarcity depends on (see worldgen_scan.py and early_tier.py): no ore,
no structure reaching into a dome, and no container outside a dome whose loot table can give out metal, diamonds, a
trident or TNT. The biome mix and Hybrid Aquatic's features that never place are only reported.
"""

from __future__ import annotations

import argparse
import collections
import json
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
import salvage
import worldgen_integrity
import worldgen_scan
import wrecks
from downloads import cached_download
from e2e import census, terrain
from region import Region, section_ids

WRECK_SEARCH = range(-64, 120)
WRECK_BARRELS = ("minecraft:barrel", "lootr:lootr_barrel")
CHUNKY_URL = "https://cdn.modrinth.com/data/fALzjamp/versions/LuFhm4eU/Chunky-NeoForge-1.4.23.jar"
CHUNKY_SHA256 = "d72f235cf1f56f2c374f52c00bdda5034524b28142305a84cfc123a3f92ad274"
# Each slot has a dome about 80% of the time, except the first, which always has one.
# Dome slots on the patched Lost Cities' 64 chunk grid (build_worldgen.DOME_GRID_*): the first is at
# chunk (40, 8), the one nearest spawn, and they repeat every 1024 blocks.
FIRST_SLOT = (640, 128)
SLOT_SPACING = 1024
# Around the outermost slots, room for a dome's window.
MARGIN = 164
# The patch also reaches back to the spawn, so the wrecks and the route to the first dome are read too: the leaks
# that matter most are the ones a player passes in chapter 1.
SPAWN_REACH = 160
WINDOW = 135
Y_MIN, Y_MAX = -70, 125
GROUND = {"sand", "gravel", "dirt", "grass_block", "clay"}
# What counts as a pass. A few air blocks hug a shell where its voxels meet the water.
MAX_SHELL_MISSING = 0.01
MAX_AIR_OUTSIDE = 200
MAX_LEAKS = 20
# The floor is flat around a dome, so there is no water below it around the dome's edge.
MAX_WATER_UNDER_FLOOR = 20
# Tunnels leave a dome along the 16 block wide chunk row and column that hold its centre.
TUNNEL_WIDTH = 16
RIM_GROUND = range(-15, -12)
# The drowned city between the first two domes, clear of their shells.
BETWEEN = (992, -32, 320)
MAX_FLOATING = 200
# Nothing reaches into a tube and no block entity is left under a block that cannot hold it. A few single air blocks
# stay sealed inside structure pieces (a trapdoor and lichen around one), a tube through a temple leaves hundreds.
MAX_STRUCTURE_AIR = 20


@dataclass(frozen=True)
class Area:
    """The rectangle that is generated and checked: `across` dome slots east and `down` south.
    Two side by side is enough for every pull request, the rare things (a village dome, a dome
    missing glass) need the wider square of the weekly soak."""
    across: int = 2
    down: int = 1

    @property
    def bounds(self) -> tuple[int, int, int, int]:
        """min x, min z, max x, max z in blocks."""
        x0, z0 = FIRST_SLOT
        return (min(x0 - MARGIN, -SPAWN_REACH), min(z0 - MARGIN, -SPAWN_REACH),
                x0 + SLOT_SPACING * (self.across - 1) + MARGIN, z0 + SLOT_SPACING * (self.down - 1) + MARGIN)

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
    # Tunnels bring plenty of glass too, but they stay below y 0 while a dome rises far above.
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
    in_tunnel = (0 <= x + origin[0] - gx) & (x + origin[0] - gx < TUNNEL_WIDTH) \
        | (0 <= z + origin[2] - gz) & (z + origin[2] - gz < TUNNEL_WIDTH)
    air = blocks == 2
    outside = (distance > radius + 0.7) & (y + Y_MIN < 150)
    air_outside = int((air & outside & ~in_tunnel).sum())
    # Inside the shell air meets water at ponds and fountains, outside it only at a leak.
    leaks = int((air & outside & touching(blocks == 3)).sum())
    horizontal = np.sqrt((x + origin[0] + 0.5 - centre[0]) ** 2 + (z + origin[2] + 0.5 - centre[2]) ** 2)
    # Only around the edge: inside, cellars and pools of the city's buildings hold water. A gap
    # under the floor is open to the sea above; flooded rooms of a buried building are not.
    edge = (horizontal > radius - 2) & (horizontal < radius + 10)
    under_floor = int(((blocks == 3) & open_to_sea(blocks) & (y + Y_MIN < RIM_GROUND.start) & edge).sum())

    rim = []
    # Between the tunnels, which leave the dome at 0, 90, 180 and 270 degrees.
    for angle in np.radians(np.arange(15, 360, 30)):
        column = blocks[int(centre[0] + (radius + 6) * np.cos(angle) - origin[0]), :,
                        int(centre[2] + (radius + 6) * np.sin(angle) - origin[2])]
        ground = np.where(column == 4)[0]
        rim.append(int(ground.max() + Y_MIN) if len(ground) else None)

    shell_missing = missing / len(directions)
    problems = []
    if shell_missing > MAX_SHELL_MISSING:
        problems.append(f"{shell_missing:.1%} of the shell is missing")
    if air_outside > MAX_AIR_OUTSIDE:
        problems.append(f"{air_outside} air blocks in the water outside the shell")
    if leaks > MAX_LEAKS:
        problems.append(f"{leaks} air blocks outside the shell touch the water")
    if under_floor > MAX_WATER_UNDER_FLOOR:
        problems.append(f"{under_floor} water blocks below the floor around the dome")
    if sum(h in RIM_GROUND for h in rim if h is not None) < 10:
        problems.append(f"ground outside the rim is not level with the dome: {rim}")
    return {"dome": [gx, gz], "present": True, "centre": [round(float(centre[0]), 1), round(float(centre[2]), 1)],
            "radius": round(radius, 1), "shell_missing": round(shell_missing, 4),
            "air_outside": air_outside, "leaks": leaks, "water_under_floor": under_floor, "rim_ground": rim, "problems": problems}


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


def holes_in_bedrock(region: Region, area: Area) -> int:
    """Blocks of the world's bottom layer in the test area that are not bedrock. Sand there has
    the void under it and falls out of the world with everything above it."""
    holes = 0
    for cx, cz in area.chunks():
        chunk = region.chunk(cx, cz)
        if not chunk:
            continue
        bottom = min(chunk["sections"], key=lambda section: section["Y"])
        palette, ids = section_ids(bottom)
        holes += int((np.array([b.split("[")[0] != "minecraft:bedrock" for b in palette])[ids[0]]).sum())
    return holes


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


def foreign_biomes(region: Region, area: Area) -> list[str]:
    found = set()
    for cx, cz in area.chunks(step=4):
        chunk = region.chunk(cx, cz)
        for section in (chunk or {}).get("sections", []):
            found.update(b for b in section.get("biomes", {}).get("palette", []) if not b.startswith("minecraft:"))
    return sorted(found)


def in_dome(domes: list[dict], x: float, z: float, margin: float = 0.0) -> bool:
    return any(d["present"] and np.hypot(x - d["centre"][0], z - d["centre"][1]) <= d["radius"] + margin for d in domes)


def structure_failures(scan: worldgen_scan.Scan, domes: list[dict]) -> list[str]:
    """Structures whose pieces reach into a dome: they pass through its glass and put their chests in its streets."""
    return [f"{start.id} started at chunk {start.chunk} and reaches into the dome at {d['dome']}"
            for start in scan.starts for d in domes
            if d["present"] and worldgen_scan.start_overlaps_dome(start, tuple(d["centre"]), d["radius"])]


def integrity_failures(region: Region, domes: list[dict]) -> list[str]:
    """Structures a tube cuts through, air left inside structures, and block entities under the wrong block.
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


def leak_failures(scan: worldgen_scan.Scan, domes: list[dict], sources: salvage.DataSources,
                  gregtech_config: str = "") -> list[str]:
    failures = [*gregtech_failures(scan, sources, gregtech_config), *fishing_failures(sources),
                *log_failures(sources), *sapling_failures(sources)]
    if scan.ores:
        failures.append(f"{sum(scan.ores.values())} ore blocks were generated, there is no ore in this world: "
                        f"{dict(scan.ores.most_common(5))}")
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
        if args.seed:
            use_seed(args.seed)
        speed, failed = pregenerate(args.java, area)
    region = Region(boot_server.SERVER / "world" / "region")
    domes = [check_dome(region, gx, gz) for gx, gz in area.domes]
    biomes = foreign_biomes(region, area)
    floating = floating_blocks(region)
    loose = loose_over_water(region)
    holes = holes_in_bedrock(region, area)
    scan = worldgen_scan.scan_chunks(region, area.chunks())
    sources = salvage.DataSources(boot_server.SERVER, boot_server.SERVER / "datapacks" / "pack-pack-worldgen")
    gregtech_config = (boot_server.SERVER / "config" / "gtceu.yaml").read_text(encoding="utf-8")
    leaks = leak_failures(scan, domes, sources, gregtech_config)
    broken_wrecks = wreck_failures(census.WorldBlocks(boot_server.SERVER / "world" / "region"))
    integrity = integrity_failures(region, domes)
    share, commonest = scan.biome_monoculture()
    hybrid = hybrid_aquatic_report(sources, scan)
    report = {"domes": domes, "foreign_biomes": biomes, "floating_blocks": floating, "loose_over_water": loose,
              "holes_in_bedrock": holes,
              "scan": {"chunks": scan.chunks, "loot_tables": dict(scan.containers.most_common()),
                       "ores": dict(scan.ores), "structure_starts": len(scan.starts),
                       "biome_monoculture": round(share, 3), "commonest_biome": commonest,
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
    if floating > MAX_FLOATING:
        failures.append(f"{floating} blocks float in the water between the domes")
    if holes:
        failures.append(f"{holes} blocks of the bottom layer are not bedrock, sand there falls out of the world")
    if loose > MAX_LOOSE_OVER_WATER:
        failures.append(f"{loose} sand or gravel blocks rest on water between the domes, they will fall")
    failures.extend(leaks)
    failures.extend(broken_wrecks)
    failures.extend(integrity)
    for d in domes:
        state = "absent" if not d["present"] else (
            f"radius {d['radius']}, shell missing {d['shell_missing']:.1%}, air outside {d['air_outside']}, "
            f"leaks {d['leaks']}, water under floor {d['water_under_floor']}")
        print(f"[worldgen] dome {d['dome']}: {state}")
    print(f"[worldgen] floating blocks between the domes: {floating}, loose ground over water: {loose}, "
          f"holes in the bedrock: {holes}")
    print(f"[worldgen] scanned {scan.chunks} chunks: {sum(scan.containers.values())} containers using "
          f"{len(scan.containers)} loot tables, {sum(scan.ores.values())} ore blocks, {len(scan.starts)} structure starts")
    print(f"[worldgen] quest wrecks: {len(wrecks.WRECKS) - len(broken_wrecks)} of {len(wrecks.WRECKS)} complete")
    print(f"[worldgen] early tier: {leaky_containers(scan, domes, sources)} containers outside the domes can give out "
          f"metal, diamonds, a trident or TNT, {len(structure_failures(scan, domes))} structures reach into a dome")
    print(f"[worldgen] structures and tubes: {len(integrity)} problems")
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
