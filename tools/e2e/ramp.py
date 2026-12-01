"""A ramp built into the flat floor: terrain the harness controls, for the governor tests and the negative control.

The ramp climbs one block per block for `height` blocks, then stays up as a plateau. It is stone, so the
floor reader and the mod's probe both see it as the floor, and it is built before the ship launches so the
oracle reads it from the region files like any other terrain.
"""

from __future__ import annotations

from dataclasses import dataclass

from e2e.terrain import NO_DATA, floor_heightfield, start_sub_mask

BLOCK = "minecraft:stone"
PLATEAU = 12


@dataclass(frozen=True)
class Ramp:
    floor: int
    x0: int
    x1: int
    z0: int
    z1: int
    height: int

    @property
    def top(self) -> int:
        """The y of the highest block of the ramp."""
        return self.floor + self.height

    def surface_at(self, x: float) -> int:
        """y of the top block of the ramp's column at x, or the floor before and after it."""
        if x < self.x0:
            return self.floor
        return self.floor + min(self.height, int(x) - self.x0 + 1)


def commands(floor: int, floor_min: int, x0: int, length: int, half_width: int, height: int, plateau: int = PLATEAU) -> list[str]:
    """`fill` commands, one per x, that lift the floor by the ramp's profile from y floor_min up."""
    z0, z1 = -half_width, half_width
    out = []
    for dx in range(length + plateau):
        top = floor + min(height, dx + 1)
        out.append(f"fill {x0 + dx} {floor_min} {z0} {x0 + dx} {top} {z1} {BLOCK}")
    return out


def build(world, x0: int = 60, length: int = 20, half_width: int = 12, height: int = 20) -> Ramp:
    """Read the floor under the footprint, build the ramp on it, and return where it is. The footprint's chunks
    are already forceloaded by the world's window."""
    world.server.rcon("save-all flush", resend=True)
    margin = 4
    bounds = (x0 - margin, -half_width - margin, x0 + length + PLATEAU + margin, half_width + margin + 1)
    field = floor_heightfield(world.server.region_dir, bounds, start_sub_mask(), cache_dir=None)
    window = field.tops[margin:-margin, margin:margin + 2 * half_width + 1]
    if (window == NO_DATA).any():
        raise RuntimeError("the floor under the ramp's footprint is not generated or not saved")
    floor, floor_min = int(window.max()), int(window.min())
    for command in commands(floor, floor_min, x0, length, half_width, height):
        world.server.rcon(command, resend=True)
    return Ramp(floor, x0, x0 + length, -half_width, half_width, height)

