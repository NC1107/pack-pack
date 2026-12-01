"""Keel clearance from a ship's pose, its hull shape and the region files, sharing nothing with the mod.

The mod's own sensing (ShipSense, TerrainProbe) is what the helm trusts, so it cannot also be what
checks the helm. This module takes the pose that Sable reports, the hull's underside as points, and the
floor heightfield read from the world on disk, and computes the gap again with different code.
"""

from __future__ import annotations

import math

import numpy as np

from e2e.terrain import Heightfield

# The start sub's pose point, Sable's centre of mass, as an offset from the build origin
# (x -10..14 long, keel at y 0, circular section centred at y 5). Telemetry may carry the real one.
DEFAULT_COM = (2.0, 4.0, 0.0)
HULL_X = range(-10, 15)
HULL_RADIUS = 5.5
HULL_CENTRE_Y = 5.0
STERN_RADIUS = 4.0
BOW_START = 8
BOW_END = 14


def cigar_radius(x: int) -> float:
    """Section radius at x: a 5.5 cylinder, an elliptical nose over x 8..14, a cosine taper to 4.0 at the transom."""
    if x > BOW_START:
        return HULL_RADIUS * math.sqrt(max(0.0, 1 - ((x - BOW_START) / (BOW_END - BOW_START)) ** 2))
    if x < -4:
        blend = (x + 4) / -6
        return STERN_RADIUS + (HULL_RADIUS - STERN_RADIUS) * (1 + math.cos(math.pi * blend)) / 2
    return HULL_RADIUS


def cigar_underside(com: tuple[float, float, float] = DEFAULT_COM, step: float = 0.5) -> np.ndarray:
    """Points on the lower surface of the cigar hull relative to the pose point, one per half block of the
    hull's length and width, as an (N, 3) array of x forward, y up, z to starboard."""
    points = []
    for x in HULL_X:
        radius = cigar_radius(x)
        for z in np.arange(-radius, radius + 1e-9, step):
            drop = min(math.sqrt(max(0.0, radius**2 - z**2)), HULL_CENTRE_Y)
            points.append((x - com[0], HULL_CENTRE_Y - drop - com[1], z - com[2]))
    return np.array(points)


def rotation(quaternion: dict) -> np.ndarray:
    """Rotation matrix of a unit quaternion given as {x, y, z, w}."""
    x, y, z, w = (quaternion[k] for k in "xyzw")
    norm = math.sqrt(x * x + y * y + z * z + w * w) or 1.0
    x, y, z, w = x / norm, y / norm, z / norm, w / norm
    return np.array([
        [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
        [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
        [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)],
    ])


def yaw_rotation(heading_degrees: float) -> np.ndarray:
    """Rotation about the vertical axis that turns +x (the bow) to a compass heading in the x,z plane."""
    a = math.radians(heading_degrees)
    return np.array([[math.cos(a), 0, -math.sin(a)], [0, 1, 0], [math.sin(a), 0, math.cos(a)]])


def pose_rotation(sample: dict) -> np.ndarray:
    if sample.get("quaternion"):
        return rotation(sample["quaternion"])
    return yaw_rotation(sample.get("heading", 0.0))


def clearance(sample: dict, field: Heightfield, underside: np.ndarray) -> tuple[float, tuple[int, int] | None]:
    """The smallest gap between the hull's underside and the floor beneath it, and where it is.
    NaN when any part of the hull is over columns the heightfield does not know."""
    pose = sample["pose"]
    origin = np.array([pose["x"], pose["y"], pose["z"]])
    world = underside @ pose_rotation(sample).T + origin
    surface = field.surface(world[:, 0], world[:, 2])
    if np.isnan(surface).any():
        return math.nan, None
    gaps = world[:, 1] - surface
    worst = int(np.argmin(gaps))
    return float(gaps[worst]), (int(math.floor(world[worst, 0])), int(math.floor(world[worst, 2])))


def aabb_floor_max(sample: dict, field: Heightfield) -> float:
    """Highest floor surface under the ship's world bounding box, NaN if any of it is unknown."""
    box = sample.get("aabb")
    if not box:
        return math.nan
    xs = np.arange(math.floor(box["min"]["x"]), math.floor(box["max"]["x"]) + 1)
    zs = np.arange(math.floor(box["min"]["z"]), math.floor(box["max"]["z"]) + 1)
    grid_x, grid_z = np.meshgrid(xs, zs, indexing="ij")
    surface = field.surface(grid_x, grid_z)
    return math.nan if np.isnan(surface).any() else float(surface.max())


def annotate(samples: list[dict], field: Heightfield, underside: np.ndarray | None = None) -> list[dict]:
    """Add an `oracle` block to every sample: clearance, where, and the floor under the bounding box."""
    underside = cigar_underside() if underside is None else underside
    for sample in samples:
        gap, where = clearance(sample, field, underside)
        known = not math.isnan(gap)
        floor_max = aabb_floor_max(sample, field)
        sample["oracle"] = {"known": known, "clearance": gap if known else None,
                            "at": list(where) if where else None,
                            "aabb_floor_max": None if math.isnan(floor_max) else floor_max}
    return samples
