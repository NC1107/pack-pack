"""What a player can dig from the sea floor near spawn, counted from the region files.

The closure solver takes sand, gravel and kelp as digs. Whether they are really there is a property of the world a
server generated, so the `ch1.recipe_closure` scenario counts them here instead of trusting a sentence in the quest book.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable
from pathlib import Path

import numpy as np

from region import Region, section_ids

# A player digs by hand a few blocks down; the cold ocean's gravel cover is 3 deep and sand lies under it.
DIG_DEPTH = 8
RADIUS_CHUNKS = 3
KELP = ("minecraft:kelp", "minecraft:kelp_plant")


def chunk_counts(chunk: dict, is_soft: Callable[[str], bool], depth: int = DIG_DEPTH) -> tuple[Counter[str], int]:
    """Blocks within `depth` of the floor of every column of a chunk, and how many kelp blocks the chunk holds.

    A column's floor is its highest block that is not soft (water, air and plants have no collision). Kelp is soft, so it
    is counted over the whole chunk instead (a player cuts a plant block as well as a head)."""
    sections = {section["Y"]: section_ids(section) for section in chunk.get("sections", []) if "block_states" in section}
    if not sections:
        return Counter(), 0
    index: dict[str, int] = {}
    layers: dict[int, np.ndarray] = {}
    for y, (palette, ids) in sections.items():
        mapped = np.array([index.setdefault(name, len(index)) for name in palette], dtype=np.int32)
        layers[y] = mapped[ids]
    low, high = min(layers), max(layers)
    air = index.setdefault("minecraft:air", len(index))
    names = sorted(index, key=index.get)
    column = np.full(((high - low + 1) * 16, 16, 16), air, dtype=np.int32)
    for y, layer in layers.items():
        column[(y - low) * 16:(y - low + 1) * 16] = layer
    hard = np.array([not is_soft(name) for name in names])[column]
    counts: Counter[str] = Counter()
    for z in range(16):
        for x in range(16):
            rows = np.flatnonzero(hard[:, z, x])
            if rows.size == 0:
                continue
            top = int(rows[-1])
            for block, n in zip(*np.unique(column[max(0, top - depth + 1):top + 1, z, x], return_counts=True), strict=True):
                counts[names[block]] += int(n)
    kelp = int(sum((column == index[name]).sum() for name in KELP if name in index))
    return counts, kelp


def census(region_dir: Path, is_soft: Callable[[str], bool], centre: tuple[int, int] = (0, 0),
           radius: int = RADIUS_CHUNKS, depth: int = DIG_DEPTH) -> tuple[Counter[str], int, int]:
    """Counts over the chunks around `centre` (block coordinates): floor blocks by name, kelp blocks, chunks read."""
    region = Region(region_dir)
    cx0, cz0 = centre[0] >> 4, centre[1] >> 4
    total: Counter[str] = Counter()
    kelp = chunks = 0
    for cx in range(cx0 - radius, cx0 + radius + 1):
        for cz in range(cz0 - radius, cz0 + radius + 1):
            chunk = region.chunk(cx, cz)
            if chunk is None:
                continue
            counts, heads = chunk_counts(chunk, is_soft, depth)
            total += counts
            kelp += heads
            chunks += 1
    return total, kelp, chunks
