"""What a finished world can still get wrong around its tubes and structures, read from the region files.

check_worldgen.py checks the domes; this covers three things it used to miss, all seen in a live world:

- A structure whose pieces reach into a tube corridor. Lost Cities lays the sealed glass tubes between domes last,
  along the 16 block wide chunk row and column of the 1024 block dome grid, and a tube cuts through whatever is there,
  leaving air in the middle of a water temple.
- Air below sea level inside a structure's pieces, outside the tubes and domes: the flood pass leaves none.
- A block entity whose block is not the one it belongs to (a spawner under water, a conduit under air). Generation
  overwrote the block and left the entity in the chunk, and the server logs "Failed to create block entity" for it
  every time the chunk loads. The chunk can be in any generation status, so these are read from every chunk in the files.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

import numpy as np

import build_worldgen as wg
from region import Region, section_ids
from worldgen_scan import Start, structure_starts

TUBE_SPACING = wg.DOME_GRID_CHUNKS * 16
TUBE_ORIGIN = (wg.DOME_GRID_OFFSET[0] * 16, wg.DOME_GRID_OFFSET[1] * 16)
TUBE_WIDTH = 16
SEA_LEVEL = wg.SEA_LEVEL
AIR = {"air", "cave_air", "void_air"}
# From the features step on, Lost Cities has flooded and built the chunk; before it the sections hold only terrain
# (or nothing at all), and a structure start there says nothing about the blocks.
BUILT = {f"minecraft:{status}" for status in ("features", "initialize_light", "light", "spawn", "full")}
# Blocks that never hold a block entity, whatever its id.
NO_BLOCK_ENTITY = AIR | {"water", "lava", "bubble_column"}
# Block entities that belong to one block (or two) only; any other block under such an entity is a mismatch.
BLOCKS_OF = {
    "minecraft:mob_spawner": {"spawner"},
    "minecraft:brushable_block": {"suspicious_sand", "suspicious_gravel"},
    "minecraft:conduit": {"conduit"},
    "minecraft:chest": {"chest", "trapped_chest"},
    "minecraft:barrel": {"barrel"},
    "minecraft:trial_spawner": {"trial_spawner"},
    "minecraft:vault": {"vault"},
}


def overlaps_corridor(low: int, high: int, origin: int) -> bool:
    """Whether the blocks low..high on one axis reach into a corridor of the grid starting at origin."""
    corridor = origin + (low - origin) // TUBE_SPACING * TUBE_SPACING
    return low < corridor + TUBE_WIDTH or high >= corridor + TUBE_SPACING


def in_corridor(x: np.ndarray, z: np.ndarray) -> np.ndarray:
    """Which of the block columns lie in a tube corridor."""
    return ((x - TUBE_ORIGIN[0]) % TUBE_SPACING < TUBE_WIDTH) | ((z - TUBE_ORIGIN[1]) % TUBE_SPACING < TUBE_WIDTH)


def crosses_tube(start: Start) -> bool:
    x1, z1, x2, z2 = start.box
    return overlaps_corridor(x1, x2, TUBE_ORIGIN[0]) or overlaps_corridor(z1, z2, TUBE_ORIGIN[1])


def tube_crossings(starts: list[Start]) -> list[str]:
    return [f"{s.id} started at chunk {s.chunk} and reaches into a tube corridor, box x {s.box[0]}..{s.box[2]}, "
            f"z {s.box[1]}..{s.box[3]}" for s in starts if crosses_tube(s)]


class Blocks:
    """Block names of chunks by position, decoded a section at a time and only when asked for."""

    def __init__(self, region: Region):
        self.region = region
        self.raw: dict[tuple[int, int], dict[int, dict] | None] = {}
        self.decoded: dict[tuple[int, int, int], tuple[list[str], np.ndarray]] = {}

    def section(self, cx: int, sy: int, cz: int):
        if (cx, cz) not in self.raw:
            chunk = self.region.chunk(cx, cz, any_status=True)
            self.raw[cx, cz] = None if chunk is None or chunk.get("Status") not in BUILT else {
                s["Y"]: s for s in chunk["sections"]}
        raw = (self.raw[cx, cz] or {}).get(sy)
        if raw is None:
            return None
        if (cx, sy, cz) not in self.decoded:
            self.decoded[cx, sy, cz] = section_ids(raw)
        return self.decoded[cx, sy, cz]

    def name_at(self, x: int, y: int, z: int) -> str | None:
        """The block's name without its namespace, None where the chunk or its section is not in the files."""
        section = self.section(x >> 4, y >> 4, z >> 4)
        if section is None:
            return None
        palette, ids = section
        return palette[ids[y & 15, z & 15, x & 15]].split(":", 1)[1]

    def air_in(self, x1: int, y1: int, z1: int, x2: int, y2: int, z2: int) -> np.ndarray:
        """Coordinates (x, y, z rows) of the air blocks in a box, inclusive, in the chunks that are in the files."""
        found = []
        for cx in range(x1 >> 4, (x2 >> 4) + 1):
            for cz in range(z1 >> 4, (z2 >> 4) + 1):
                for sy in range(y1 >> 4, (y2 >> 4) + 1):
                    if (section := self.section(cx, sy, cz)) is None:
                        continue
                    palette, ids = section
                    # Only the part of the section inside the box, a block at a time on each axis.
                    low = (max(x1 - cx * 16, 0), max(y1 - sy * 16, 0), max(z1 - cz * 16, 0))
                    high = (min(x2 - cx * 16, 15), min(y2 - sy * 16, 15), min(z2 - cz * 16, 15))
                    part = ids[low[1]:high[1] + 1, low[2]:high[2] + 1, low[0]:high[0] + 1]
                    air = np.array([p.split(":", 1)[1] in AIR for p in palette])[part]
                    cells = np.argwhere(air)[:, [2, 0, 1]] + (low[0] + cx * 16, low[1] + sy * 16, low[2] + cz * 16)
                    found.append(cells)
        return np.concatenate(found) if found else np.zeros((0, 3), int)


def structure_air(region: Region, starts: list[Start], domes: list[dict]) -> Counter:
    """Air blocks at or below sea level inside the pieces of each kind of structure, outside the tubes and the domes."""
    blocks = Blocks(region)
    counts: Counter = Counter()
    for start in starts:
        cells: set[tuple[int, int, int]] = set()
        for x1, y1, z1, x2, y2, z2 in start.pieces:
            air = blocks.air_in(x1, y1, z1, x2, min(y2, SEA_LEVEL), z2)
            if not len(air):
                continue
            air = air[~in_corridor(air[:, 0], air[:, 2])]
            for dome in domes:
                if dome["present"]:
                    air = air[np.hypot(air[:, 0] + 0.5 - dome["centre"][0], air[:, 2] + 0.5 - dome["centre"][1])
                              > dome["radius"]]
            cells.update(map(tuple, air.tolist()))
        counts[start.id] += len(cells)
    return +counts


@dataclass(frozen=True)
class StaleEntity:
    id: str
    pos: tuple[int, int, int]
    block: str | None
    status: str

    def __str__(self) -> str:
        return f"{self.id} at {self.pos} under {self.block or 'nothing'} (chunk status {self.status})"


def is_stale(entity_id: str, block: str | None) -> bool:
    return block is None or block in NO_BLOCK_ENTITY or (entity_id in BLOCKS_OF and block not in BLOCKS_OF[entity_id])


def scan(region: Region, chunks) -> tuple[list[Start], list[StaleEntity]]:
    """The structure starts of every chunk in the files, and the block entities of its built chunks that sit under
    a block that cannot hold them, in one read of the chunks."""
    starts, stale = [], []
    for cx, cz in chunks:
        chunk = region.chunk(cx, cz, any_status=True)
        if not chunk:
            continue
        starts.extend(structure_starts(chunk))
        if chunk.get("Status") not in BUILT:
            continue
        sections = {s["Y"]: s for s in chunk["sections"]}
        decoded: dict[int, tuple[list[str], np.ndarray]] = {}
        for entity in chunk.get("block_entities", []):
            x, y, z = entity["x"], entity["y"], entity["z"]
            raw = sections.get(y >> 4)
            if raw is not None and y >> 4 not in decoded:
                decoded[y >> 4] = section_ids(raw)
            block = None
            if raw is not None:
                palette, ids = decoded[y >> 4]
                block = palette[ids[y & 15, z & 15, x & 15]].split(":", 1)[1]
            if is_stale(entity["id"], block):
                stale.append(StaleEntity(entity["id"], (x, y, z), block, chunk["Status"].removeprefix("minecraft:")))
    return starts, stale
