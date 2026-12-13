"""Keel clearance from a ship's pose, its hull's blocks and the region files, sharing nothing with the mod.

The mod's own sensing (ShipSense, TerrainProbe) is what the helm trusts, so it cannot also be what
checks the helm. This module takes the pose that Sable reports, the hull's underside from the start sub's
block map (tools/start_sub.py, weighed by tools/hull_model.py), and the floor heightfield read from the world
on disk, and computes the gap again with different code.

Floors follow the mod's convention (ship_v1.schema.json): a floor y is the y of the highest hard block of a
column, and a clearance counts from its top face, floor y + 1.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from e2e.terrain import Heightfield, Occupancy

SWEEP_STEP = 0.5
# A hull cell counts as touching a world block when they come this close: the mod's pose and Sable's differ by less.
TOUCH_INFLATE = 0.05
CELL_REACH = 1.42
# Telemetry rounds pos, quat and com_local to this many decimals (ShipJson.array), so the hull points rebuilt here can
# sit a little off the mod's own. A point that close to a column's edge may be over either column, and over a step in
# the floor the two readings differ by a whole block, so the oracle says how far its clearance can move.
TELEMETRY_DECIMALS = 4
# Ground this far over a hull point is an overhang to the oracle, not a wall it is inside: a hull point is never that far under
# the top of a column it touches, and it is the glass tubes over the ravines that it tells apart.
OVERHANG_GAP = 12.0


@dataclass(frozen=True)
class HullShape:
    """The hull in build coordinates: the bottom corners of the lowest solid block of every column, the
    centre of mass the hull model weighs, and the min corner of the solid blocks, which the plot's min corner
    (plot_min in telemetry) is."""

    underside: np.ndarray
    com: tuple[float, float, float]
    min_corner: tuple[int, int, int]
    cells: np.ndarray | None = None


def hull_shape(blocks: dict | None = None) -> HullShape:
    """The shape of the launched start sub (thruster seated, screw mounted), or of any block map of the same form."""
    import hull_model
    import start_sub
    blocks = start_sub.launched_blocks() if blocks is None else blocks
    solid = hull_model.solid_cells(blocks)
    lowest: dict[tuple[int, int], int] = {}
    for x, y, z in solid:
        lowest[(x, z)] = min(y, lowest.get((x, z), y))
    corners = [(x + dx, y, z + dz) for (x, z), y in lowest.items() for dx in (0, 1) for dz in (0, 1)]
    masses = np.array([hull_model.mass_of(blocks[c], hull_model.HULL_MASS) for c in solid])
    centres = np.array([(x + 0.5, y + 0.5, z + 0.5) for x, y, z in solid])
    com = tuple(float(v) for v in (centres * masses[:, None]).sum(axis=0) / masses.sum())
    min_corner = tuple(min(c[i] for c in solid) for i in range(3))
    return HullShape(np.unique(np.array(corners, dtype=float), axis=0), com, min_corner,
                     np.array(sorted(solid), dtype=int))


def rotation(quat) -> np.ndarray:
    """Rotation matrix of a unit quaternion given as [x, y, z, w]."""
    x, y, z, w = quat
    norm = math.sqrt(x * x + y * y + z * z + w * w) or 1.0
    x, y, z, w = x / norm, y / norm, z / norm, w / norm
    return np.array([
        [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
        [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
        [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)],
    ])


def compass_rotation(heading: float) -> np.ndarray:
    """Rotation about the vertical axis that turns the bow (+x) to a compass bearing (0 north, 90 east)."""
    a = math.radians(heading - 90.0)
    return np.array([[math.cos(a), 0, -math.sin(a)], [0, 1, 0], [math.sin(a), 0, math.cos(a)]])


def pose_rotation(sample: dict) -> np.ndarray:
    if sample.get("quat"):
        return rotation(sample["quat"])
    return compass_rotation(sample.get("heading", 90.0))


def com_in_build(sample: dict, shape: HullShape) -> tuple[np.ndarray, str]:
    """The centre of mass in build coordinates: the mod's own when telemetry carries it, else the model's."""
    if sample.get("com_local") is not None and sample.get("plot_min") is not None:
        offset = np.array(sample["com_local"], dtype=float) - np.array(sample["plot_min"], dtype=float)
        return np.array(shape.min_corner, dtype=float) + offset, "telemetry"
    return np.array(shape.com), "model"


def world_points(sample: dict, shape: HullShape, pos=None, rot: np.ndarray | None = None) -> np.ndarray:
    com, _ = com_in_build(sample, shape)
    origin = np.array(sample["pos"] if pos is None else pos, dtype=float)
    rot = pose_rotation(sample) if rot is None else rot
    return (shape.underside - com) @ rot.T + origin


def under_overhangs(surface: np.ndarray, points: np.ndarray, occupancy: Occupancy | None) -> np.ndarray:
    """The floor under points whose column has ground far over them: a glass tube bridging a ravine is not what a ship
    in the ravine sits on, so the floor there is the highest hard block at or under the point, as the mod's probe reads it.
    A point inside rock keeps the column's top, which is where the ship would have to climb to."""
    if occupancy is None:
        return surface
    over = np.nonzero(surface - points[:, 1] > OVERHANG_GAP)[0]
    if not len(over):
        return surface
    surface = surface.copy()
    i = np.floor(points[over, 0]).astype(int) - occupancy.x0
    k = np.floor(points[over, 2]).astype(int) - occupancy.z0
    j = np.floor(points[over, 1]).astype(int) - occupancy.y0
    inside = (i >= 0) & (i < occupancy.hard.shape[0]) & (k >= 0) & (k < occupancy.hard.shape[2]) & (j >= 0) & (j < occupancy.hard.shape[1])
    for n, point in enumerate(over):
        if not inside[n] or occupancy.hard[i[n], j[n], k[n]]:
            continue
        below = np.nonzero(occupancy.hard[i[n], :j[n], k[n]])[0]
        surface[point] = occupancy.y0 + (below[-1] + 1.0 if len(below) else 0.0)
    return surface


def lowest_gap(points: np.ndarray, field: Heightfield, occupancy: Occupancy | None = None,
               ) -> tuple[float, int | None, tuple[int, int, int] | None]:
    """The smallest gap of points over the floor, the floor y there and that column. NaN if any point is unmapped."""
    surface = under_overhangs(field.surface(points[:, 0], points[:, 2]), points, occupancy)
    if np.isnan(surface).any():
        return math.nan, None, None
    gaps = points[:, 1] - surface
    worst = int(np.argmin(gaps))
    floor = int(surface[worst]) - 1
    return float(gaps[worst]), floor, (int(math.floor(points[worst, 0])), floor, int(math.floor(points[worst, 2])))


def clearance(sample: dict, field: Heightfield, shape: HullShape, occupancy: Occupancy | None = None,
              ) -> tuple[float, int | None, tuple[int, int, int] | None]:
    """The smallest gap between the hull's bottom corners and the floor's top face beneath them."""
    return lowest_gap(world_points(sample, shape), field, occupancy)


def pose_precision(shape: HullShape) -> float:
    """How far a hull point rebuilt from rounded telemetry can be from the mod's: the rounding of pos and of
    com_local on each axis, plus the turn a rounded quaternion makes (at most twice its error) over the hull's reach."""
    unit = 0.5 * 10.0 ** -TELEMETRY_DECIMALS
    reach = float(np.linalg.norm(shape.underside - np.array(shape.com), axis=1).max())
    turn = 2.0 * math.sqrt(4.0) * unit
    return 2.0 * math.sqrt(3.0) * unit + turn * reach


def clearance_range(sample: dict, field: Heightfield, shape: HullShape, occupancy: Occupancy | None = None) -> tuple[float, float]:
    """The lowest and highest value the clearance can take when every hull point may be anywhere within
    pose_precision of where the rounded pose puts it. NaN if any point is unmapped."""
    points = world_points(sample, shape)
    precision = pose_precision(shape)
    offsets = (-precision, 0.0, precision)
    surfaces = np.stack([under_overhangs(field.surface(points[:, 0] + dx, points[:, 2] + dz), points, occupancy)
                         for dx in offsets for dz in offsets])
    if np.isnan(surfaces).any():
        return math.nan, math.nan
    gaps = points[:, 1] - surfaces
    return float(gaps.min()) - precision, float(gaps.max(axis=0).min()) + precision


def slerp(a, b, t: float) -> np.ndarray:
    """Normalised linear interpolation of two [x, y, z, w] quaternions along the short way."""
    a, b = np.array(a, dtype=float), np.array(b, dtype=float)
    if np.dot(a, b) < 0:
        b = -b
    q = (1 - t) * a + t * b
    return q / (np.linalg.norm(q) or 1.0)


def swept_clearance(previous: dict | None, sample: dict, field: Heightfield, shape: HullShape, occupancy: Occupancy | None = None) -> float:
    """The smallest gap along the path from the previous sample's pose to this one, every half block of travel,
    so a grounding between two samples is still seen."""
    if previous is None or not previous.get("loaded", True):
        return clearance(sample, field, shape, occupancy)[0]
    a, b = np.array(previous["pos"], dtype=float), np.array(sample["pos"], dtype=float)
    steps = max(1, math.ceil(float(np.linalg.norm(b - a)) / SWEEP_STEP))
    worst = math.inf
    for i in range(steps + 1):
        t = i / steps
        if previous.get("quat") and sample.get("quat"):
            rot = rotation(slerp(previous["quat"], sample["quat"], t))
        else:
            rot = pose_rotation(sample if t > 0.5 else previous)
        gap = lowest_gap(world_points(sample, shape, a + (b - a) * t, rot), field, occupancy)[0]
        if math.isnan(gap):
            return math.nan
        worst = min(worst, gap)
    return worst


def separating_axes(rot: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """The 15 candidate separating axes of a hull cell (a unit cube turned by rot) against an axis-aligned world
    cube, and the cell's own half-extent along each: the world's three axes, the cell's three, and their nine
    cross products. They depend on the pose only, so one set serves every cell of the hull."""
    ship = [rot[:, j] for j in range(3)]
    world = list(np.eye(3))
    axes = [*world, *ship, *(np.cross(u, e) for u in ship for e in world)]
    kept = [a / np.linalg.norm(a) for a in axes if np.linalg.norm(a) > 1e-9]
    axes = np.array(kept)
    reach = 0.5 * np.abs(axes @ rot).sum(axis=1)
    return axes, reach


def touching_cells(sample: dict, occupancy: Occupancy, shape: HullShape, inflate: float = TOUCH_INFLATE):
    """The hull's cells that touch a hard world block: (ship cell in build coordinates, world cell) pairs.

    Every solid cell of the hull is a unit cube turned by the pose, and it is tested exactly (separating axes)
    against every hard world cube within reach, each inflated by `inflate`. This is the 3D check that does not look
    down: a hull's side against a wall is a touch like its keel on the floor, whatever block of the hull it is."""
    if shape.cells is None or not len(shape.cells):
        return []
    com, _ = com_in_build(sample, shape)
    rot = pose_rotation(sample)
    centres = (shape.cells + 0.5 - com) @ rot.T + np.array(sample["pos"], dtype=float)
    base = np.floor(centres).astype(int)
    offsets = np.array([(i, j, k) for i in (-1, 0, 1) for j in (-1, 0, 1) for k in (-1, 0, 1)])
    pair_cells = (base[:, None, :] + offsets[None, :, :]).reshape(-1, 3)
    pair_ship = np.repeat(np.arange(len(shape.cells)), len(offsets))
    hard = occupancy.at(pair_cells)
    pair_cells, pair_ship = pair_cells[hard], pair_ship[hard]
    if not len(pair_cells):
        return []
    delta = (pair_cells + 0.5) - centres[pair_ship]
    near = np.abs(delta).max(axis=1) <= CELL_REACH + inflate
    delta, pair_cells, pair_ship = delta[near], pair_cells[near], pair_ship[near]
    axes, reach = separating_axes(rot)
    world_reach = (0.5 + inflate) * np.abs(axes).sum(axis=1)
    separated = (np.abs(delta @ axes.T) > (reach + world_reach)[None, :]).any(axis=1)
    return [(tuple(int(v) for v in shape.cells[i]), tuple(int(v) for v in c))
            for i, c in zip(pair_ship[~separated], pair_cells[~separated], strict=True)]


def touch_block(sample: dict, occupancy: Occupancy, shape: HullShape) -> dict:
    """The `touch` entry of a sample's oracle block: how many hull cells touch the world, and the first pair."""
    if not occupancy.covers(sample["pos"][0], sample["pos"][2]):
        return {"known": False, "cells": 0, "first": None}
    pairs = touching_cells(sample, occupancy, shape)
    first = min(pairs, key=lambda p: (p[1][1], p[1][0], p[1][2])) if pairs else None
    return {"known": True, "cells": len({p[0] for p in pairs}), "first": None if first is None
            else {"cell": list(first[0]), "world": list(first[1])}}


def annotate_sample(sample: dict, previous: dict | None, field: Heightfield, shape: HullShape,
                    occupancy: Occupancy | None = None) -> dict:
    """Add an `oracle` block to a loaded sample: clearance, the range the telemetry's rounding leaves it in, the floor
    under it, where, and the swept gap from the previous sample's pose (None when there is none). With an occupancy it also says which cells of the
    hull touch the world, in `touch`."""
    gap, floor, at = clearance(sample, field, shape, occupancy)
    low, high = clearance_range(sample, field, shape, occupancy)
    swept = swept_clearance(previous, sample, field, shape, occupancy)
    known = not math.isnan(gap)
    sample["oracle"] = {"known": known, "clearance": gap if known else None, "floor_below": floor,
                        "clearance_range": [low, high] if known else None,
                        "at": list(at) if at else None,
                        "swept_clearance": None if math.isnan(swept) else swept,
                        "com_source": com_in_build(sample, shape)[1]}
    if occupancy is not None:
        sample["oracle"]["touch"] = touch_block(sample, occupancy, shape)
    return sample


def annotate(samples: list[dict], field: Heightfield, shape: HullShape | None = None,
             occupancy: Occupancy | None = None) -> list[dict]:
    """annotate_sample over a run's samples in time order."""
    shape = hull_shape() if shape is None else shape
    previous = None
    for sample in samples:
        if not sample.get("loaded", True):
            previous = None
            continue
        annotate_sample(sample, previous, field, shape, occupancy)
        previous = sample
    return samples
