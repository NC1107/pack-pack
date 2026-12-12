"""The sea floor as a heightfield, read from region files.

A column's floor is its highest block that a ship can hit: everything except the soft blocks a hull
sails through. A block is soft when none of its states has a collision shape, which is what Sable's
hull collides with. The ocean floor heightmap is not used, because it is computed from the world's own
idea of "motion blocking" and differs from what Sable's collision sees, which is how a route ended up
on a ridge nobody had mapped.

The soft list comes from the game, not from this file: `/packpack terrain soft` prints it from the live
registry, `tools/e2e_run.py soft-blocks --update` commits it as soft_blocks.json beside this module,
and the world.soft_blocks scenario fails when a server's list differs from the committed one, so a
mod update that changes collision cannot silently move the oracle's idea of ground.

Blocks are told apart by name, so the heightfield also remembers the name of the block on top of every
column; a route that is blocked by something unexpected says what it is.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable
from dataclasses import dataclass
from functools import cache
from pathlib import Path

import numpy as np

import world_layers
from e2e.result import REPO
from region import Region, section_ids

NO_DATA = -999
SOFT_FILE = Path(__file__).with_name("soft_blocks.json")
DEFAULT_Y_MAX = 150
CACHE_DIR = REPO / "run" / "e2e" / "cache"
# The origin the committed floor_top.npy was written with: x -64..704, z -192..256.
LEGACY_ORIGIN = (-64, -192)  # layers: ok an x and z, not a height



class SoftListMissing(FileNotFoundError):
    pass


def namespaced(block: str) -> str:
    """The registry id of a block name: properties dropped, `minecraft:` added to a bare name."""
    name = block.split("[", 1)[0]
    return name if ":" in name else f"minecraft:{name}"


def read_soft(path: Path) -> list[str]:
    """The sorted ids of a soft block file: a JSON array of namespaced ids."""
    ids = json.loads(path.read_text())
    if not isinstance(ids, list) or not all(isinstance(i, str) and ":" in i for i in ids):
        raise ValueError(f"{path} is not a JSON array of namespaced block ids")
    return ids


def render_soft(ids: Iterable[str]) -> str:
    """The text of a soft block file: sorted, one id a line, the way the mod writes it."""
    ordered = sorted(set(ids))
    return "[\n" + ",\n".join(f'  "{i}"' for i in ordered) + "\n]\n" if ordered else "[]\n"


# Not a list of plant names kept by hand: a name says nothing about collision (a tube sponge is hard, a harp sponge is
# soft, a sea pickle is hard), and the hull collides with whatever has a collision shape.
@cache
def soft_blocks() -> frozenset[str]:
    if not SOFT_FILE.is_file():
        raise SoftListMissing(f"{SOFT_FILE} is missing: run `python3 tools/e2e_run.py soft-blocks --update`")
    return frozenset(read_soft(SOFT_FILE))


def soft_digest() -> str:
    """Names the committed list, for cache keys: a heightfield read with another list is another heightfield."""
    return hashlib.sha256(SOFT_FILE.read_bytes()).hexdigest()[:12] if SOFT_FILE.is_file() else "none"


def is_soft(block: str) -> bool:
    return namespaced(block) in soft_blocks()


def diff_soft(live: Iterable[str], committed: Iterable[str]) -> tuple[list[str], list[str]]:
    """Ids the live server has and the committed list lacks, and the other way round, each sorted."""
    live, committed = set(live), set(committed)
    return sorted(live - committed), sorted(committed - live)


def soft_report(added: list[str], removed: list[str], limit: int = 12) -> str:
    """What changed in the soft list, naming ids: empty when nothing did."""
    def part(label: str, ids: list[str]) -> str:
        more = f" (+{len(ids) - limit} more)" if len(ids) > limit else ""
        return f"{len(ids)} {label}: {', '.join(ids[:limit])}{more}" if ids else ""
    return "; ".join(p for p in (part("now soft", added), part("no longer soft", removed)) if p)


@dataclass
class Heightfield:
    """tops[x - x0, z - z0] is the y of the highest hard block in that column, NO_DATA where unknown.
    ids, when present, index names with the block that is there."""

    tops: np.ndarray
    x0: int
    z0: int
    ids: np.ndarray | None = None
    names: tuple[str, ...] = ()

    @property
    def bounds(self) -> tuple[int, int, int, int]:
        """min x, min z, max x, max z, max exclusive."""
        return self.x0, self.z0, self.x0 + self.tops.shape[0], self.z0 + self.tops.shape[1]

    def top(self, x: int, z: int) -> int:
        i, j = x - self.x0, z - self.z0
        if 0 <= i < self.tops.shape[0] and 0 <= j < self.tops.shape[1]:
            return int(self.tops[i, j])
        return NO_DATA

    def block(self, x: int, z: int) -> str | None:
        """Name of the block on top of a column, if the heightfield knows names."""
        i, j = x - self.x0, z - self.z0
        if self.ids is None or not (0 <= i < self.tops.shape[0] and 0 <= j < self.tops.shape[1]):
            return None
        return self.names[int(self.ids[i, j])] if self.tops[i, j] != NO_DATA else None

    def surface(self, xs, zs) -> np.ndarray:
        """Height of the floor's upper face (top block y + 1) under world positions, NaN where unknown."""
        i = np.floor(np.asarray(xs, dtype=float)).astype(int) - self.x0
        j = np.floor(np.asarray(zs, dtype=float)).astype(int) - self.z0
        inside = (i >= 0) & (i < self.tops.shape[0]) & (j >= 0) & (j < self.tops.shape[1])
        tops = self.tops[np.clip(i, 0, self.tops.shape[0] - 1), np.clip(j, 0, self.tops.shape[1] - 1)]
        known = inside & (tops != NO_DATA)
        return np.where(known, tops.astype(float) + 1.0, np.nan)

    def flattened(self, box: tuple[int, int, int, int], value: int) -> Heightfield:
        """A copy with the columns of box (min x, min z, max x, max z, max exclusive) set to value.
        For heightfields recorded with the start sub standing in them, which is not terrain."""
        tops = self.tops.copy()
        x_lo, z_lo, x_hi, z_hi = box
        tops[max(0, x_lo - self.x0):max(0, x_hi - self.x0), max(0, z_lo - self.z0):max(0, z_hi - self.z0)] = value
        return Heightfield(tops, self.x0, self.z0, self.ids, self.names)

    def save(self, path: Path) -> None:
        """A bare .npy of the tops with the origin in a .json beside it, the format of floor_top.npy."""
        path.parent.mkdir(parents=True, exist_ok=True)
        np.save(path, self.tops)
        path.with_suffix(".json").write_text(json.dumps({"origin": [self.x0, self.z0]}) + "\n")

    @classmethod
    def load(cls, path: Path, origin: tuple[int, int] | None = None) -> Heightfield:
        """Read a .npy heightfield. The origin comes from the argument, a .json next to it, or the legacy one."""
        sidecar = path.with_suffix(".json")
        if origin is None and sidecar.is_file():
            origin = tuple(json.loads(sidecar.read_text())["origin"])
        x0, z0 = origin or LEGACY_ORIGIN
        return cls(np.load(path).astype(np.int16), x0, z0)


def chunk_tops(chunk: dict, chunk_x: int, chunk_z: int, mask: Iterable[tuple[int, int, int]] = frozenset(),
               y_max: int = DEFAULT_Y_MAX, names: dict[str, int] | None = None) -> tuple[np.ndarray, np.ndarray]:
    """Top hard block y per column of one chunk as [z][x] (NO_DATA where the column is all soft) and the
    index in `names` of that block. Blocks listed in mask (world x, y, z) count as soft."""
    names = {} if names is None else names
    tops = np.full((16, 16), NO_DATA, np.int16)
    block_ids = np.zeros((16, 16), np.uint16)
    local_mask = [(x - chunk_x * 16, y, z - chunk_z * 16) for x, y, z in mask
                  if 0 <= x - chunk_x * 16 < 16 and 0 <= z - chunk_z * 16 < 16]
    for section in chunk["sections"]:
        base = section["Y"] * 16
        if base > y_max:
            continue
        palette, ids = section_ids(section)
        solid = np.array([not is_soft(b) for b in palette])[ids]
        for x, y, z in local_mask:
            if 0 <= y - base < 16:
                solid[y - base, z, x] = False
        if base + 15 > y_max:
            solid[y_max - base + 1:] = False
        top_layer = 15 - solid[::-1].argmax(axis=0)
        candidate = np.where(solid.any(axis=0), base + top_layer, NO_DATA).astype(np.int16)
        better = candidate > tops
        if not better.any():
            continue
        palette_ids = np.take_along_axis(ids, top_layer[None], axis=0)[0]
        section_names = np.array([names.setdefault(b, len(names)) for b in palette], np.uint16)[palette_ids]
        tops = np.where(better, candidate, tops)
        block_ids = np.where(better, section_names, block_ids)
    return tops, block_ids


def missing_chunks(region_dir: Path, chunks: Iterable[tuple[int, int]]) -> list[tuple[int, int]]:
    """The chunks (chunk x, chunk z) of `chunks` that the region files hold no fully generated chunk for."""
    region = Region(region_dir)
    return sorted(c for c in chunks if region.chunk(*c) is None)


def cache_key(region_dir: Path, bounds: tuple[int, int, int, int], mask: frozenset, y_max: int) -> str:
    """Changes whenever a region file under the box is rewritten, or the box, mask or soft list change."""
    min_x, min_z, max_x, max_z = bounds
    digest = hashlib.sha256(f"{soft_digest()}|{bounds}|{y_max}|{sorted(mask)}".encode())
    for rx in range(min_x >> 9, ((max_x - 1) >> 9) + 1):
        for rz in range(min_z >> 9, ((max_z - 1) >> 9) + 1):
            path = region_dir / f"r.{rx}.{rz}.mca"
            stat = path.stat() if path.is_file() else None
            digest.update(f"{path.name}:{stat.st_mtime_ns if stat else 0}:{stat.st_size if stat else 0}".encode())
    return digest.hexdigest()[:20]


def floor_heightfield(region_dir: Path, bounds: tuple[int, int, int, int], mask: Iterable[tuple[int, int, int]] = (),
                      y_max: int = DEFAULT_Y_MAX, cache_dir: Path | None = CACHE_DIR) -> Heightfield:
    """Heightfield of the box (min x, min z, max x, max z, max exclusive), cached by region file mtime."""
    mask = frozenset(mask)
    min_x, min_z, max_x, max_z = bounds
    cached = cache_dir / f"floor-{cache_key(region_dir, bounds, mask, y_max)}.npz" if cache_dir else None
    if cached and cached.is_file():
        with np.load(cached) as data:
            return Heightfield(data["tops"], min_x, min_z, data["ids"], tuple(data["names"].tolist()))
    tops = np.full((max_x - min_x, max_z - min_z), NO_DATA, np.int16)
    block_ids = np.zeros(tops.shape, np.uint16)
    names: dict[str, int] = {}
    region = Region(region_dir)
    for cx in range(min_x >> 4, ((max_x - 1) >> 4) + 1):
        for cz in range(min_z >> 4, ((max_z - 1) >> 4) + 1):
            chunk = region.chunk(cx, cz)
            if not chunk:
                continue
            chunk_top, chunk_ids = chunk_tops(chunk, cx, cz, mask, y_max, names)
            x_lo, x_hi = max(cx * 16, min_x), min(cx * 16 + 16, max_x)
            z_lo, z_hi = max(cz * 16, min_z), min(cz * 16 + 16, max_z)
            window = (slice(x_lo - min_x, x_hi - min_x), slice(z_lo - min_z, z_hi - min_z))
            source = (slice(z_lo - cz * 16, z_hi - cz * 16), slice(x_lo - cx * 16, x_hi - cx * 16))
            tops[window] = chunk_top[source].T
            block_ids[window] = chunk_ids[source].T
    name_list = tuple(sorted(names, key=names.get))
    if cached:
        cached.parent.mkdir(parents=True, exist_ok=True)
        np.savez(cached, tops=tops, ids=block_ids, names=np.array(name_list))
    return Heightfield(tops, min_x, min_z, block_ids, name_list)


@dataclass
class Occupancy:
    """hard[x - x0, y - y0, z - z0] is True where the world has a block with a collision shape, as the soft list
    tells them apart. Cells outside the box read as open, so a caller checks `covers` first."""

    hard: np.ndarray
    x0: int
    y0: int
    z0: int

    def covers(self, x: float, z: float, margin: float = 0.0) -> bool:
        return (self.x0 + margin <= x < self.x0 + self.hard.shape[0] - margin
                and self.z0 + margin <= z < self.z0 + self.hard.shape[2] - margin)

    def at(self, cells: np.ndarray) -> np.ndarray:
        """Whether each integer world cell (n, 3) is a hard block."""
        cells = np.asarray(cells)
        i, j, k = cells[:, 0] - self.x0, cells[:, 1] - self.y0, cells[:, 2] - self.z0
        inside = ((i >= 0) & (i < self.hard.shape[0]) & (j >= 0) & (j < self.hard.shape[1])
                  & (k >= 0) & (k < self.hard.shape[2]))
        out = np.zeros(len(cells), dtype=bool)
        out[inside] = self.hard[i[inside], j[inside], k[inside]]
        return out


def occupancy(region_dir: Path, bounds: tuple[int, int, int, int], y_range: tuple[int, int] = (world_layers.MIN_Y, DEFAULT_Y_MAX),
              mask: Iterable[tuple[int, int, int]] = ()) -> Occupancy:
    """The 3D hard blocks of the box (min x, min z, max x, max z, max exclusive) between y_range's two heights,
    inclusive, read from region files. Blocks in mask (world x, y, z) count as open."""
    min_x, min_z, max_x, max_z = bounds
    y_lo, y_hi = y_range
    hard = np.zeros((max_x - min_x, y_hi - y_lo + 1, max_z - min_z), dtype=bool)
    region = Region(region_dir)
    for cx in range(min_x >> 4, ((max_x - 1) >> 4) + 1):
        for cz in range(min_z >> 4, ((max_z - 1) >> 4) + 1):
            chunk = region.chunk(cx, cz)
            if not chunk:
                continue
            x_lo, x_hi = max(cx * 16, min_x), min(cx * 16 + 16, max_x)
            z_lo, z_hi = max(cz * 16, min_z), min(cz * 16 + 16, max_z)
            for section in chunk["sections"]:
                base = section["Y"] * 16
                if base + 15 < y_lo or base > y_hi:
                    continue
                palette, ids = section_ids(section)
                solid = (~np.array([is_soft(b) for b in palette]))[ids].transpose(2, 0, 1)  # x, y, z
                y_from, y_to = max(base, y_lo), min(base + 15, y_hi)
                hard[x_lo - min_x:x_hi - min_x, y_from - y_lo:y_to - y_lo + 1, z_lo - min_z:z_hi - min_z] = solid[
                    x_lo - cx * 16:x_hi - cx * 16, y_from - base:y_to - base + 1, z_lo - cz * 16:z_hi - cz * 16]
    for x, y, z in mask:
        if min_x <= x < max_x and y_lo <= y <= y_hi and min_z <= z < max_z:
            hard[x - min_x, y - y_lo, z - min_z] = False
    return Occupancy(hard, min_x, y_lo, min_z)


def start_sub_mask(origin: tuple[int, int, int] | None = None) -> frozenset[tuple[int, int, int]]:
    """World positions of every block of the start sub and its escape pod, which are not terrain. The crater the
    sub lies in is terrain."""
    import build_worldgen
    import start_sub
    origin = origin or (0, build_worldgen.START_ORIGIN_Y, 0)
    cells = set(start_sub.blocks()) | set(start_sub.escape_pod())
    ox, oy, oz = origin
    return frozenset((x + ox, y + oy, z + oz) for x, y, z in cells)
