"""Read blocks and biomes straight from a world's region files, without running the game."""

from __future__ import annotations

import math
import zlib
from pathlib import Path

import numpy as np

import nbt


class Region:
    """Chunks of one dimension's region folder: the fully generated ones, or with `any_status` the unfinished ones too
    (the border of a pre-generated square, or a world that was stopped, holds chunks in earlier steps)."""

    def __init__(self, region_dir: Path):
        self.region_dir = region_dir
        self.files: dict[tuple[int, int], bytes | None] = {}

    def chunk(self, cx: int, cz: int, any_status: bool = False) -> dict | None:
        key = (cx >> 5, cz >> 5)
        if key not in self.files:
            path = self.region_dir / f"r.{key[0]}.{key[1]}.mca"
            self.files[key] = path.read_bytes() if path.is_file() else None
        data = self.files[key]
        if data is None:
            return None
        i = 4 * ((cx & 31) + (cz & 31) * 32)
        offset = int.from_bytes(data[i:i + 3], "big") * 4096
        if offset == 0:
            return None
        length = int.from_bytes(data[offset:offset + 4], "big")
        if data[offset + 4] != 2:
            return None
        try:
            chunk = nbt.read_bytes(zlib.decompress(data[offset + 5:offset + 4 + length]))
        except (zlib.error, ValueError, IndexError):
            return None  # still being written
        return chunk if any_status or chunk.get("Status") == "minecraft:full" else None


    def present_chunks(self) -> list[tuple[int, int]]:
        """Every chunk the region files hold, of any status."""
        found = []
        for path in sorted(self.region_dir.glob("r.*.mca")):
            _, rx, rz, _ = path.name.split(".")
            data = path.read_bytes()[:4096]
            found += [(int(rx) * 32 + i % 32, int(rz) * 32 + i // 32) for i in range(1024)
                      if data[4 * i:4 * i + 3] != b"\0\0\0"]
        return found


def section_ids(section: dict) -> tuple[list[str], np.ndarray]:
    """Palette and a 16x16x16 (y, z, x) array of palette indices for one chunk section."""
    states = section.get("block_states", {})
    palette = [p["Name"] for p in states.get("palette", [{"Name": "minecraft:air"}])]
    if len(palette) == 1:
        return palette, np.zeros((16, 16, 16), dtype=np.int32)
    bits = max(4, math.ceil(math.log2(len(palette))))
    per_long = 64 // bits
    words = np.array([w & ((1 << 64) - 1) for w in states["data"]], dtype=np.uint64)
    shifts = np.arange(per_long, dtype=np.uint64) * np.uint64(bits)
    ids = ((words[:, None] >> shifts[None, :]) & np.uint64((1 << bits) - 1)).reshape(-1)[:4096]
    return palette, ids.astype(np.int32).reshape(16, 16, 16)


def biome_at(chunk: dict, x: int, y: int, z: int) -> str | None:
    """The biome of the 4x4x4 cell holding a block, by world position, or None where the chunk has no section there."""
    section = next((s for s in chunk["sections"] if s["Y"] == y >> 4), None)
    if section is None:
        return None
    biomes = section.get("biomes", {})
    palette = biomes.get("palette", [])
    if len(palette) == 1:
        return palette[0]
    bits = max(1, math.ceil(math.log2(len(palette))))
    per_long = 64 // bits
    cell = (((y & 15) >> 2) << 4) | (((z & 15) >> 2) << 2) | ((x & 15) >> 2)
    word = biomes["data"][cell // per_long] & ((1 << 64) - 1)
    return palette[(word >> ((cell % per_long) * bits)) & ((1 << bits) - 1)]
