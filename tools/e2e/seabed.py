"""The gravel patches on the sand sea floor, counted from a heightfield and the blocks above it.

build_worldgen lays `seabed_gravel_patch` on sand floors (about two disks per chunk, radius 2 to 5,
`SEABED_GRAVEL_DEPTH` blocks deep), so a player who digs the floor near spawn finds gravel to dig. A patch counts here when it is a run of columns whose highest hard
block is gravel, joined side to side or corner to corner, and it is reachable when what is above that block is open
water (or another block without collision), not stone or sand laid over it.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np

import build_worldgen
from e2e.terrain import NO_DATA, Heightfield
from region import Region, biome_at

GRAVEL = "minecraft:gravel"
SAND = "minecraft:sand"


@dataclass(frozen=True)
class Patch:
    cells: tuple[tuple[int, int], ...]

    @property
    def size(self) -> int:
        return len(self.cells)

    @property
    def centre(self) -> tuple[float, float]:
        return (sum(x for x, _ in self.cells) / self.size, sum(z for _, z in self.cells) / self.size)


def top_blocks(field: Heightfield, box: tuple[int, int, int, int]) -> dict[tuple[int, int], str]:
    """The name of the highest hard block of every known column of the box (min x, min z, max x, max z, max exclusive)."""
    min_x, min_z, max_x, max_z = box
    out = {}
    for x in range(min_x, max_x):
        for z in range(min_z, max_z):
            if field.top(x, z) != NO_DATA and (name := field.block(x, z)) is not None:
                out[(x, z)] = name
    return out


def patches(tops: dict[tuple[int, int], str], block: str = GRAVEL) -> list[Patch]:
    """The runs of columns whose top block is `block`, joined side to side and corner to corner."""
    wanted = {cell for cell, name in tops.items() if name == block}
    found = []
    while wanted:
        start = wanted.pop()
        run, queue = [start], deque([start])
        while queue:
            x, z = queue.popleft()
            for dx in (-1, 0, 1):
                for dz in (-1, 0, 1):
                    near = (x + dx, z + dz)
                    if near in wanted:
                        wanted.discard(near)
                        run.append(near)
                        queue.append(near)
        found.append(Patch(tuple(sorted(run))))
    return sorted(found, key=lambda p: p.cells[0])


def chunk_count(box: tuple[int, int, int, int]) -> int:
    min_x, min_z, max_x, max_z = box
    return ((max_x - min_x) // 16) * ((max_z - min_z) // 16)


def buried(field: Heightfield, found: list[Patch], open_above: Callable[[int, int, int], bool]) -> list[tuple[int, int]]:
    """The columns of the patches with something solid over their gravel: `open_above(x, y, z)` says whether the block
    at that position has no collision."""
    return [cell for patch in found for cell in patch.cells if not open_above(cell[0], field.top(*cell) + 1, cell[1])]


def depths(field: Heightfield, found: list[Patch], block_at: Callable[[int, int, int], str | None],
           limit: int = 8) -> list[int]:
    """How many gravel blocks each column of the patches holds, counted down from its top (at most `limit`)."""
    out = []
    for patch in found:
        for x, z in patch.cells:
            top = field.top(x, z)
            depth = 0
            while depth < limit and block_at(x, top - depth, z) == GRAVEL:
                depth += 1
            out.append(depth)
    return out


def share(tops: dict[tuple[int, int], str], block: str) -> float:
    return float(np.mean([name == block for name in tops.values()])) if tops else 0.0


def cover_of(biome: str | None) -> str | None:
    """The cover build_worldgen lays over a biome's sea floor: sand, mixed or gravel, None for any other biome."""
    name = (biome or "").removeprefix("minecraft:")
    return next((cover for cover, biomes in build_worldgen.SEABED_COVER.items() if name in biomes), None)


def covers(region: Region, field: Heightfield, box: tuple[int, int, int, int]) -> dict[tuple[int, int], str | None]:
    """The seabed cover of every known column of the box, from the biome at its floor block."""
    min_x, min_z, max_x, max_z = box
    out: dict[tuple[int, int], str | None] = {}
    chunks: dict[tuple[int, int], dict | None] = {}
    for x in range(min_x, max_x):
        for z in range(min_z, max_z):
            top = field.top(x, z)
            if top == NO_DATA:
                continue
            key = (x >> 4, z >> 4)
            if key not in chunks:
                chunks[key] = region.chunk(*key)
            chunk = chunks[key]
            out[(x, z)] = cover_of(biome_at(chunk, x, top, z)) if chunk else None
    return out


def chunks_with_cover(column_cover: dict[tuple[int, int], str | None], wanted: tuple[str, ...]) -> int:
    """How many chunks have most of their known columns under one of the covers."""
    tally: dict[tuple[int, int], list[int]] = {}
    for (x, z), cover in column_cover.items():
        counts = tally.setdefault((x >> 4, z >> 4), [0, 0])
        counts[0] += cover in wanted
        counts[1] += 1
    return sum(1 for hit, total in tally.values() if hit * 2 > total)
