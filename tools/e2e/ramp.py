"""A ramp built into the flat floor: terrain the harness controls, for the governor tests and the negative control.

The ramp climbs one block per block for `height` blocks, then stays up as a plateau. It is stone, so the
floor reader and the mod's probe both see it as the floor, and it is built before the ship launches so the
oracle reads it from the region files like any other terrain.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from e2e.terrain import NO_DATA, floor_heightfield, start_sub_mask

BLOCK = "minecraft:stone"
PLATEAU = 12
APPROACH = 45
LAUNCH_REACH = 5
WATER = "minecraft:water"


@dataclass(frozen=True)
class Ramp:
    floor: int
    x0: int
    x1: int
    z0: int
    z1: int
    height: int


def level_commands(tops: np.ndarray, x_start: int, floor: int, half_width: int) -> list[str]:
    """`fill` commands, one per x, that make every column of the strip exactly `floor`: stone under it, water above it."""
    z0, z1 = -half_width, half_width
    out = []
    for dx, column in enumerate(tops):
        low, high = int(column.min()), int(column.max())
        if low < floor:
            out.append(f"fill {x_start + dx} {low} {z0} {x_start + dx} {floor} {z1} {BLOCK}")
        if high > floor:
            out.append(f"fill {x_start + dx} {floor + 1} {z0} {x_start + dx} {high} {z1} {WATER}")
    return out


def commands(floor: int, x0: int, length: int, half_width: int, height: int, plateau: int = PLATEAU) -> list[str]:
    """`fill` commands, one per x, that lift the level floor by the ramp's profile."""
    z0, z1 = -half_width, half_width
    out = []
    for dx in range(length + plateau):
        top = floor + min(height, dx + 1)
        out.append(f"fill {x0 + dx} {floor + 1} {z0} {x0 + dx} {top} {z1} {BLOCK}")
    return out


def build(world, x0: int = 60, length: int = 20, half_width: int = 12, height: int = 20) -> Ramp:
    """Level the strip the ship flies along to the floor it launches over, then build the ramp on it. Natural terrain is
    not flat: its slopes and bumps would trip the governor before the ramp, and the highest column under the footprint
    would put the ramp's floor above what the ship can hover over. The footprint's chunks are already forceloaded by
    the world's window."""
    world.server.rcon("save-all flush", resend=True)
    margin = 4
    start = x0 - APPROACH
    bounds = (start - margin, -half_width - margin, x0 + length + PLATEAU + margin, half_width + margin + 1)
    field = floor_heightfield(world.server.region_dir, bounds, start_sub_mask(), cache_dir=None)
    strip = field.tops[margin:-margin, margin:margin + 2 * half_width + 1]
    if (strip == NO_DATA).any():
        raise RuntimeError("the floor under the ramp's footprint is not generated or not saved")
    floor = int(np.median(strip[:LAUNCH_REACH]))
    for command in level_commands(strip, start, floor, half_width) + commands(floor, x0, length, half_width, height):
        world.server.rcon(command, resend=True)
    return Ramp(floor, x0, x0 + length, -half_width, half_width, height)
