"""Where the field guide's quests sit on a tab: clusters like islands on a chart, not rows of a table.

Each cluster has a header (an icon and a title, drawn as chapter images) with its members spread round it on a
sunflower spiral (each one a golden angle on from the last, the radius growing with the square root of the count), so a
cluster of any size comes out round and evenly packed. A small nudge per quest, taken from a hash of its key, keeps the spiral from looking drawn with a compass.
Clusters then go down the tab left to right, each one tucked in as close to the last as it fits, alternating above and
below so the tab reads like a scattered archipelago. Everything is a function of the keys and the counts: the same
book lays out the same way every time.
"""

from __future__ import annotations

import hashlib
import math
from collections.abc import Sequence
from dataclasses import dataclass

GOLDEN_ANGLE = math.pi * (3 - math.sqrt(5))
# Spiral scale and the first slot used, so the header (drawn larger) has room in the middle. With these the closest two
# members are about 1.3 apart, and a quest is 1 wide.
SPIRAL_SCALE = 0.95
FIRST_SLOT = 3.0
NUDGE = 0.12
# The space left between two clusters' outer rings, and how far up or down the next cluster may step.
CLUSTER_GAP = 1.2
STAGGER = (0.0, -0.55, 0.5, -0.35, 0.6)
# How much each candidate position moves along when a cluster still overlaps one already placed.
STEP = 0.25
HEADER_SIZE = 1.4


@dataclass(frozen=True)
class Placed:
    centre: tuple[float, float]
    members: tuple[tuple[float, float], ...]
    radius: float


def unit_hash(*parts: str) -> float:
    """A number in [-1, 1) that only depends on the parts."""
    digest = hashlib.sha256("/".join(parts).encode()).digest()
    return int.from_bytes(digest[:4], "big") / 2**31 - 1


def spiral(keys: Sequence[str]) -> list[tuple[float, float]]:
    """Offsets from a cluster's centre for each key, in order."""
    spots = []
    for index, key in enumerate(keys):
        radius = SPIRAL_SCALE * math.sqrt(index + FIRST_SLOT)
        angle = index * GOLDEN_ANGLE
        spots.append((radius * math.cos(angle) + NUDGE * unit_hash(key, "x"),
                      radius * math.sin(angle) + NUDGE * unit_hash(key, "y")))
    return spots


def ring(count: int) -> float:
    """How far out a cluster of `count` members reaches, a quest's half width included."""
    return SPIRAL_SCALE * math.sqrt(max(count, 1) - 1 + FIRST_SLOT) + NUDGE + 0.5


def archipelago(clusters: Sequence[Sequence[str]]) -> list[Placed]:
    """Each cluster's centre and its members' positions, the first cluster at the origin."""
    placed: list[Placed] = []
    for number, keys in enumerate(clusters):
        radius = ring(len(keys))
        if not placed:
            centre = (0.0, 0.0)
        else:
            last = placed[-1]
            y = STAGGER[number % len(STAGGER)] * (last.radius + radius)
            x = last.centre[0]
            while any(math.dist((x, y), p.centre) < p.radius + radius + CLUSTER_GAP for p in placed):
                x += STEP
            centre = (x, y)
        members = tuple((centre[0] + dx, centre[1] + dy) for dx, dy in spiral(keys))
        placed.append(Placed(centre, members, radius))
    return placed
