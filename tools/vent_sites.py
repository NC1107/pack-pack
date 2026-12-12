"""Where the hydrothermal vent fields are: the same arithmetic as VentLayout in the tweaks mod and SeaFloor in the
patched Lost Worlds, which tests/test_worldgen.py holds to the same numbers, so the checks find the fields the world
made without reading the world."""

from __future__ import annotations

import math
import re
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
LAYOUT_SOURCE = REPO / "tools/tweaks-mod/src/main/java/dev/nc1107/packpack/VentLayout.java"
MASK = (1 << 64) - 1


def constant(name: str, source: Path = LAYOUT_SOURCE) -> int:
    """A constant of a Java source by name (VentLayout.java unless told otherwise), read from the source so there is one place for the number."""
    match = re.search(rf"\b{name} = (-?(?:0x)?[0-9a-fA-F]+)L?;", source.read_text())
    return int(match.group(1), 0)


CELL = constant("CELL")
ORIGIN = (constant("ORIGIN_X"), constant("ORIGIN_Z"))
FREE_RADIUS = constant("FREE_RADIUS")
JITTER = constant("JITTER")
FLOOR_Y = constant("FLOOR_Y")
FLAT_RADIUS = constant("FLAT_RADIUS")
FIELD_RADIUS = constant("FIELD_RADIUS")
CENTRAL_HEIGHT = constant("CENTRAL_HEIGHT")
SALT = constant("SALT")
RIM_RADIUS = constant("RIM_RADIUS")
CLEARANCE = constant("CLEARANCE")
GROW_MINUTES = constant("GROW_TICKS", REPO / "tools/tweaks-mod/src/main/java/dev/nc1107/packpack/VentFields.java") // 1200


def mix(z: int) -> int:
    z &= MASK
    z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & MASK
    z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & MASK
    return z ^ (z >> 31)


def jitter(cell_x: int, cell_z: int, axis: int) -> int:
    h = mix(mix(cell_x * 0x9E3779B97F4A7C15 + SALT) ^ ((cell_z * 0xC2B2AE3D27D4EB4F + axis) & MASK))
    signed = h - (1 << 64) if h >= 1 << 63 else h
    return signed % (2 * JITTER + 1) - JITTER


def site(cell_x: int, cell_z: int) -> tuple[int, int] | None:
    """The centre of a cell's vent field, None for a cell too near the start."""
    base_x, base_z = ORIGIN[0] + CELL * cell_x, ORIGIN[1] + CELL * cell_z
    if math.hypot(base_x, base_z) < FREE_RADIUS:
        return None
    return base_x + jitter(cell_x, cell_z, 0), base_z + jitter(cell_x, cell_z, 1)


def sites(min_x: float, min_z: float, max_x: float, max_z: float) -> list[tuple[int, int]]:
    """The vent fields whose centres lie in a box."""
    found = []
    for i in range(math.floor((min_x - ORIGIN[0]) / CELL) - 1, math.ceil((max_x - ORIGIN[0]) / CELL) + 2):
        for j in range(math.floor((min_z - ORIGIN[1]) / CELL) - 1, math.ceil((max_z - ORIGIN[1]) / CELL) + 2):
            at = site(i, j)
            if at and min_x <= at[0] <= max_x and min_z <= at[1] <= max_z:
                found.append(at)
    return found
