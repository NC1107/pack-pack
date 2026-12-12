"""The sea floor the start sub crashed on: a furrow she slid along, berms pushed up beside it and a wave of sediment at her bow.

Heights are counted in cells above the build origin's bottom layer: the untouched floor tops out at SINK (every cell
below it is floor), the furrow cuts down to 0 under the hull, and a berm or the bow wave stands above SINK. Everything is
deterministic: the same noise function, no random numbers, so the generated build functions never change on their own.
"""

from __future__ import annotations

import math
from collections.abc import Collection, Iterable
from dataclasses import dataclass

Cell = tuple[int, int, int]

WATER = "minecraft:water"
SAND = "minecraft:sand"
GRAVEL = "minecraft:gravel"
COARSE_DIRT = "minecraft:coarse_dirt"
MUD = "minecraft:mud"
# What the crash moved, and so what the launch lifts out of the box and puts back (the tag packpack_tweaks:crash_sediment).
SEDIMENT = (SAND, GRAVEL, COARSE_DIRT, MUD)

DEPTH = 2.3
HULL_WIDTH = 7.0
SKID_END_WIDTH = 2.2
BERM_HEIGHT = 1.2
PORT_LIST = 0.8
BOW_WAVE = 3.9
NOISE = 0.5
HALO = 9
WASH_HEIGHT = 34
# The door's ladder foot: the ground within this many cells is scoured down to the floor, and rises from there.
SCOUR_CORE = 2.0
SCREW_CLEARANCE = 1

BENT_PLATE = "minecraft:deepslate_tile_slab[type=bottom,waterlogged=true]"
BENT_STAIRS = "minecraft:deepslate_tile_stairs[facing={facing},half=bottom,shape=straight,waterlogged=true]"
SHARD = "minecraft:light_blue_stained_glass_pane[waterlogged=true]"
CRATE = "minecraft:barrel[facing={facing}]"
CHAIN = "minecraft:chain[axis=x,waterlogged=true]"


@dataclass(frozen=True)
class Site:
    """What the crash has to work around, all relative to the build origin."""
    sink: int
    occupied: Collection[Cell]
    hull: Collection[Cell]
    box: tuple[Cell, Cell]
    skid_length: int
    pod_x: range
    pod_z: range
    door_front: Cell
    ladder_column: tuple[int, int]
    screw: Iterable[Cell]


def _hash(x: int, z: int, seed: int) -> float:
    n = (x * 374761393 + z * 668265263 + seed * 1442695041) & 0xFFFFFFFF
    n = ((n ^ (n >> 13)) * 1274126177) & 0xFFFFFFFF
    return ((n ^ (n >> 16)) & 0xFFFFFFFF) / 2**32


def _smooth(t: float) -> float:
    t = min(1.0, max(0.0, t))
    return t * t * (3 - 2 * t)


def _noise(x: float, z: float, scale: float, seed: int) -> float:
    """Value noise in 0..1, smooth over `scale` cells."""
    gx, gz = x / scale, z / scale
    ix, iz = math.floor(gx), math.floor(gz)
    fx, fz = _smooth(gx - ix), _smooth(gz - iz)
    a, b = _hash(ix, iz, seed), _hash(ix + 1, iz, seed)
    c, d = _hash(ix, iz + 1, seed), _hash(ix + 1, iz + 1, seed)
    return (a + (b - a) * fx) * (1 - fz) + (c + (d - c) * fx) * fz


def heights(site: Site) -> dict[tuple[int, int], int]:
    """The surface of every column of the crash site, as the number of solid cells in it."""
    (x0, _, _), (x1, _, _) = site.box
    reach = reach_of(site)
    px0, px1 = site.pod_x[0], site.pod_x[-1]
    pz0, pz1 = site.pod_z[0], site.pod_z[-1]
    ladder_x, ladder_z = site.ladder_column
    surface: dict[tuple[int, int], int] = {}

    def height(x: int, z: int) -> float:
        aft = _smooth((x - (x0 - site.skid_length)) / (site.skid_length - 2)) ** 1.6
        fore = 1 - _smooth((x - (x1 - 8)) / 10)
        width = SKID_END_WIDTH + (HULL_WIDTH - SKID_END_WIDTH) * aft
        width *= 1 - 0.3 * _smooth((x - (x1 - 8)) / 10)
        centre = -2.0 * _smooth((x0 - x) / site.skid_length) if x < x0 else 0.0
        width *= 1 + 0.5 * (_noise(x, z, 4.5, 11) - 0.5)
        u = (z - centre) / width
        trough = 0.5 + 0.5 * math.cos(math.pi * min(abs(u), 1.0))
        depth = DEPTH * aft * fore
        level = site.sink - depth * trough
        hullzone = _smooth((x - (x0 - 3)) / 6) * (1 - _smooth((x - x1) / 6))
        if u < 0:
            level += PORT_LIST * hullzone * (1 - trough) * (1 - _smooth(abs(u) - 1))
        berm = BERM_HEIGHT * _smooth((x - (x0 - site.skid_length + 4)) / (site.skid_length - 8)) * fore
        berm *= (1.1 if u < 0 else 0.8) * (0.7 + 0.6 * _noise(x, z, 5.0, 23))
        level += berm * math.exp(-(((abs(u) - 1.2) / 0.42) ** 2))
        level += BOW_WAVE * math.exp(-(((x - (x1 + 2.5)) / 5.5) ** 2 + (z / 9.0) ** 2)) * (0.75 + 0.5 * _noise(x, z, 4.0, 31))
        approach = math.hypot(x - ladder_x, z - ladder_z)
        if approach <= SCOUR_CORE:
            return 0.0
        level = min(level, 0.5 * (approach - SCOUR_CORE))
        beyond_x = max(px0 - x, 0, x - px1)
        beyond_z = max(pz0 - 1 - z, 0, z - (pz1 + 1))
        level = max(level, site.sink - 1 - 0.5 * math.hypot(beyond_x, beyond_z))
        step = math.hypot(x - site.door_front[0], z - site.door_front[2])
        level = max(level, site.sink - 0.5 * step)
        level += (NOISE * (2 * _noise(x, z, 3.2, 41) - 1) + 0.3 * (2 * _noise(x, z, 1.8, 43) - 1)) * min(1.0, abs(level - site.sink) / 0.8)
        return max(level, 0.0)

    for x in range(reach[0], reach[1] + 1):
        for z in range(reach[2], reach[3] + 1):
            surface[(x, z)] = math.floor(height(x, z) + 0.5)
    return surface


def reach_of(site: Site) -> tuple[int, int, int, int]:
    """The columns the crash can change: x from the far end of the skid to the end of the bow wave, z across the berms."""
    (x0, _, z0), (x1, _, z1) = site.box
    return x0 - site.skid_length, x1 + 14, z0 - 7, z1 + 7


def _mix(x: int, y: int, z: int, kind: str) -> str:
    patch = _noise(x, z + y * 3, 4.0, 53)
    value = 0.85 * patch + 0.15 * _hash(x, z + y * 7, 59)
    cuts = {
        "hull": (MUD, 0.35, COARSE_DIRT, 0.6, SAND, 0.85, GRAVEL),
        "floor": (COARSE_DIRT, 0.22, SAND, 0.6, GRAVEL, 0.88, MUD),
        "berm": (SAND, 0.5, GRAVEL, 0.85, COARSE_DIRT, 0.96, MUD),
        "fill": (SAND, 0.72, GRAVEL, 0.92, COARSE_DIRT, 1.1, MUD),
        "halo": (COARSE_DIRT, 0.12, GRAVEL, 0.62, SAND, 1.1, SAND),
    }[kind]
    for block, limit in zip(cuts[0::2], cuts[1::2], strict=False):
        if value < limit:
            return block
    return cuts[-1]


def _debris(site: Site, surface: dict[tuple[int, int], int]) -> dict[Cell, str]:
    """A few pieces of her torn off along the skid, on the floor beside the furrow and in it: bent plates and stairs
    (vanilla deepslate tile plating, never her relic hull, which a player would break for free hull), light blue glass shards, a
    chain and a couple of crates. Sparse on purpose."""
    pieces = [
        (15, 3, BENT_PLATE), (16, 3, BENT_STAIRS.format(facing="east")), (18, -3, CRATE.format(facing="up")),
        (21, 2, SHARD), (22, 2, SHARD), (24, -3, BENT_STAIRS.format(facing="north")), (25, -3, BENT_PLATE),
        (27, 1, CHAIN), (28, 1, CHAIN), (29, -2, CRATE.format(facing="east")), (31, 2, SHARD), (14, -4, SHARD),
    ]
    stern = site.box[0][0]
    cells: dict[Cell, str] = {}
    for aft, z, block in pieces:
        x = stern - aft
        cells[(x, surface[(x, z)], z)] = block
    return cells


def crater(site: Site) -> dict[Cell, str]:
    """The sea floor the crash moved, cell by cell: water where it was dug out and washed clear, sediment where it was
    piled up or pressed, debris on top. A cell the sea floor already holds is not listed."""
    (bx0, by0, bz0), (bx1, by1, bz1) = site.box
    surface = heights(site)
    sink = site.sink
    hull = set(site.hull)
    columns_of_hull = {(x, z) for x, _, z in site.occupied}
    cells: dict[Cell, str] = {}

    scarred = {column for column, top in surface.items() if top != sink} | columns_of_hull
    near_scar = {}
    for (x, z) in scarred:
        for dx in range(-HALO, HALO + 1):
            for dz in range(-HALO, HALO + 1):
                column = (x + dx, z + dz)
                if column in surface:
                    near_scar[column] = min(near_scar.get(column, HALO + 1), math.hypot(dx, dz))
    washed = {(x + dx, z + dz) for (x, z) in scarred for dx in range(-2, 3) for dz in range(-2, 3)}

    clearance = {(x + dx, y + dy, z + dz) for x, y, z in site.screw for dx in range(-SCREW_CLEARANCE, SCREW_CLEARANCE + 1)
                 for dy in range(-SCREW_CLEARANCE, SCREW_CLEARANCE + 1) for dz in range(-SCREW_CLEARANCE, SCREW_CLEARANCE + 1)}
    blocked: dict[tuple[int, int], int] = {}
    for x, y, z in (*site.occupied, *clearance):
        blocked[(x, z)] = min(blocked.get((x, z), y), y)

    def beside_hull(x: int, y: int, z: int) -> bool:
        return any((x + dx, y + dy, z + dz) in hull for dx in (-2, -1, 0, 1, 2) for dy in (-2, -1, 0, 1, 2) for dz in (-2, -1, 0, 1, 2))

    def put(cell: Cell, block: str) -> None:
        if cell not in site.occupied:
            cells[cell] = block

    for (x, z) in sorted(washed):
        for y in range(sink, sink + WASH_HEIGHT):
            put((x, y, z), WATER)
    for (x, z), top in sorted(surface.items()):
        inside = bx0 <= x <= bx1 and bz0 <= z <= bz1
        top = min(top, blocked.get((x, z), top))
        if inside:
            low, high = by0, max(top, sink)
        elif top < sink:
            low, high = top - 1, sink
        else:
            low, high = sink, top
        for y in range(min(low, top), max(high, top)):
            if y >= top:
                put((x, y, z), WATER)
            elif y >= sink or inside or y == top - 1:
                exposed = y == top - 1
                kind = "hull" if beside_hull(x, y, z) else ("floor" if top < sink else "berm") if exposed else "fill"
                put((x, y, z), _mix(x, y, z, kind))
        if top == sink and (x, z) in near_scar and not inside:
            chance = 0.55 * (1 - near_scar[(x, z)] / (HALO + 1)) ** 1.5
            if _hash(x, z, 67) < chance:
                put((x, sink - 1, z), _mix(x, sink - 1, z, "halo"))
    for cell, block in _debris(site, surface).items():
        put(cell, block)
    return cells
