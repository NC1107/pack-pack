"""A heading keeper: what a player at the wheel does, as a function of the last sample.

The ship steers by the PORT and STBD levers. Between chunks of sprinted time the keeper reads the heading and the
bearing to the next waypoint and holds the right lever (or neither) until the next chunk, which is how the voyage
scenarios steer toward the first dome without a client.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

DEADBAND_DEG = 4.0
SWITCH_RADIUS = 12.0
ARRIVE_RADIUS = 20.0


def bearing(frm: tuple[float, float], to: tuple[float, float]) -> float:
    """Compass bearing (0 north, 90 east, z grows south) from one x, z to another."""
    return math.degrees(math.atan2(to[0] - frm[0], -(to[1] - frm[1]))) % 360.0


def wrap(angle: float) -> float:
    return (angle + 180.0) % 360.0 - 180.0


def keeper_levers(heading: float, wanted: float, deadband: float = DEADBAND_DEG) -> dict[str, bool]:
    """STBD turns the bow clockwise on the compass (towards a larger heading), PORT counter-clockwise."""
    error = wrap(wanted - heading)
    return {"PORT": error < -deadband, "STBD": error > deadband}


@dataclass
class Waypoints:
    points: list[tuple[float, float]]
    index: int = 0
    reached: list[int] = field(default_factory=list)

    @property
    def target(self) -> tuple[float, float]:
        return self.points[min(self.index, len(self.points) - 1)]

    @property
    def final(self) -> tuple[float, float]:
        return self.points[-1]

    def advance(self, pos: tuple[float, float]) -> None:
        """Move on to the next waypoint once the ship is within the switch radius of this one (never past the last)."""
        while self.index < len(self.points) - 1 and math.dist(pos, self.points[self.index]) < SWITCH_RADIUS:
            self.reached.append(self.index)
            self.index += 1

    def arrived(self, pos: tuple[float, float], radius: float = ARRIVE_RADIUS) -> bool:
        return math.dist(pos, self.final) <= radius

    def steer(self, sample: dict) -> dict[str, bool]:
        pos = (sample["pos"][0], sample["pos"][2])
        self.advance(pos)
        return keeper_levers(sample["heading"], bearing(pos, self.target))
