"""The dome airlock's pier as the patched Lost Cities builds it (Spheres.Pier), and where the start sub lies docked at it.

Every dome's airlock door stands at the sea end of a pier: it leaves the glass at street level, climbs
world_layers.AIRLOCK_RISE steps and ends in a landing raised over the basin's bottom, with a ladder down the pier's head
to the sea floor. The door is at the height of the start sub's side door when the helm docks her over the basin's bottom,
and the pier is narrow enough to pass between her bow planes and her stern fins.

`cells` is the pier's blueprint, which check_worldgen compares with the world, and `berth_gap` is the nearest gap from the
pier's door at which the sub lies with her door level with it and every hull block DOCK_CLEARANCE blocks clear of anything
solid: the first row of DockRule.plan, which tries lifts over the door only when no gap at its height clears.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from pathlib import Path

import numpy as np

import start_sub
import world_layers as layers

Cell = tuple[int, int, int]

# The tweaks mod's dome city tests walk in from the pier's landing, so they read its blueprint from here
# (tests/test_airlock_pier.py keeps it the same as kind_at; `python3 tools/airlock_pier.py` rewrites it).
FIXTURE = Path(__file__).resolve().parent.parent / "tests" / "e2e" / "fixtures" / "airlock_pier.json"

# What a cell of the pier is. The frame, the support and the door are what a chapter 1 player cannot break; the inside
# is air (dry); the steps, the barrel and the ladder are what the profile names.
FRAME, SUPPORT, STEP, DOOR, LIGHT, INSIDE, LADDER = "frame", "support", "step", "door", "light", "inside", "ladder"
SEALING = frozenset({FRAME, SUPPORT, DOOR})
# Blocks the vestibule runs back into the dome from where the pier leaves the glass, and the air over every floor.
VESTIBULE = 4
HEADROOM = 2
CACHE_DEPTH = 2
# How far the helm's plan looks out from the door for a berth (DockRule.GAP and GAP_MAX).
GAP_MIN, GAP_MAX = 2, 12


def floor_at(along: int) -> int:
    """The floor's top block over the street: the street in the vestibule, each step of the flight, the landing past it."""
    return max(0, min(along, layers.AIRLOCK_RISE))


def kind_at(along: int, across: int, up: int) -> str | None:
    """What the pier puts in a cell: `along` from the mouth in the glass (0) out to the door, `across` -1 to 1 (2 behind the cache) and `up`
    from the street's top block. None is a cell the pier leaves as it was (the sea under its landing, the dome)."""
    rise, length = layers.AIRLOCK_RISE, layers.AIRLOCK_PIER
    if along > length:
        return LADDER if across == 0 and up <= rise else None
    if across == 2:
        # The cache barrel and the terminal over it are set into the wall on this side, and a player can break the
        # barrel: a second layer of frame behind them keeps the sea out.
        cache_column = along == length - CACHE_DEPTH
        return FRAME if cache_column and rise + 1 <= up <= rise + HEADROOM else None
    floor = floor_at(along)
    roof = max(floor, floor_at(along + 1)) + HEADROOM + 1
    head = along == length
    if up > roof:
        # The lights sit on the glass roof, outside it: a player who breaks one opens nothing to the sea.
        lit = head or along == length - CACHE_DEPTH or along == (rise + 1) // 2
        return LIGHT if up == roof + 1 and across == 0 and lit else None
    if up < floor:
        return SUPPORT if along <= rise or head else None
    if across != 0:
        return FRAME
    if up == floor:
        return STEP if 1 <= along <= rise else FRAME
    if up == roof:
        return FRAME
    return DOOR if head else INSIDE


def out_of(centre: tuple[float, float], door: Cell) -> tuple[int, int]:
    """The way the door faces, out to sea: the axis it lies farthest from the dome's centre along (CouncilSite.out)."""
    dx, dz = door[0] - centre[0], door[2] - centre[1]
    if abs(dx) >= abs(dz):
        return (1 if dx >= 0 else -1, 0)
    return (0, 1 if dz >= 0 else -1)


def blueprint() -> list[tuple[int, int, int, str]]:
    """Every cell the pier puts something in, as (along, across, up, kind) from the mouth in the glass (kind_at)."""
    return [(along, across, up, kind)
            for along in range(-VESTIBULE, layers.AIRLOCK_PIER + 2)
            for across in (-1, 0, 1, 2)
            for up in range(layers.AIRLOCK_RISE + HEADROOM + 3)
            if (kind := kind_at(along, across, up)) is not None]


def fixture_text() -> str:
    """The blueprint as the tweaks mod's tests read it (FIXTURE), one cell a line."""
    rows = ",\n".join(f"    [{along}, {across}, {up}, \"{kind}\"]" for along, across, up, kind in blueprint())
    return f'{{\n  "rise": {layers.AIRLOCK_RISE},\n  "pier": {layers.AIRLOCK_PIER},\n  "cells": [\n{rows}\n  ]\n}}\n'


def cells(door: Cell, out: tuple[int, int]) -> dict[Cell, str]:
    """Every cell of the pier whose lower door block is `door`, facing `out`, with what goes in it."""
    side = (-out[1], out[0])
    street = door[1] - layers.AIRLOCK_RISE - 1
    mouth = (door[0] - out[0] * layers.AIRLOCK_PIER, door[2] - out[1] * layers.AIRLOCK_PIER)
    return {(mouth[0] + out[0] * along + side[0] * across, street + up, mouth[1] + out[1] * along + side[1] * across): kind
            for along, across, up, kind in blueprint()}


def cache_cell(door: Cell, out: tuple[int, int]) -> Cell:
    """The cache barrel: in the landing's wall two blocks in from the door, on the clockwise side (CouncilSite)."""
    side = (-out[1], out[0])
    return door[0] - out[0] * CACHE_DEPTH + side[0], door[1], door[2] - out[1] * CACHE_DEPTH + side[1]


def sub_hull(blocks: dict[Cell, str] | None = None) -> list[Cell]:
    """The launched start sub's blocks, as offsets from her side door's lower block in her own frame (bow +x, starboard +z)."""
    blocks = start_sub.launched_blocks() if blocks is None else blocks
    anchor = start_sub.door_cells()[0]
    return [(x - anchor[0], y - anchor[1], z - anchor[2]) for (x, y, z), block in blocks.items() if block != "minecraft:air"]


def berthed(door: Cell, out: tuple[int, int], gap: int, hull: Iterable[Cell]) -> list[Cell]:
    """Where the hull's blocks lie with her side door `gap` blocks out from the airlock door at its height, beam-on to it
    with her starboard side toward the dome (DockRule.berth)."""
    bow = (-out[1], out[0])
    starboard = (-out[0], -out[1])
    at = (door[0] + out[0] * gap, door[1], door[2] + out[1] * gap)
    return [(at[0] + dx * bow[0] + dz * starboard[0], at[1] + dy, at[2] + dx * bow[1] + dz * starboard[1]) for dx, dy, dz in hull]


def berth_gap(door: Cell, out: tuple[int, int], solid: Callable[[Cell], bool], hull: Iterable[Cell] | None = None) -> int | None:
    """The nearest gap, in whole blocks from the airlock door to the sub's side door, at which no hull block lies within
    DOCK_CLEARANCE blocks of a solid cell with her door level with the airlock's; None when none up to GAP_MAX clears."""
    hull = list(sub_hull() if hull is None else hull)
    reach = layers.DOCK_CLEARANCE
    berths = {gap: np.array(berthed(door, out, gap, hull)) for gap in range(GAP_MIN, GAP_MAX + 1)}
    every = np.concatenate(list(berths.values()))
    low, high = every.min(axis=0) - reach, every.max(axis=0) + reach
    shape = tuple(high - low + 1)
    solids = np.zeros(shape, dtype=bool)
    for index in np.ndindex(*shape):
        solids[index] = solid(tuple(int(v) for v in low + index))
    # A cell is blocked when a solid cell is within `reach` of it along every axis: the solid cells grown by that much.
    blocked = np.zeros(shape, dtype=bool)
    padded = np.pad(solids, reach)
    span = 2 * reach + 1
    for dx in range(span):
        for dy in range(span):
            for dz in range(span):
                blocked |= padded[dx:dx + shape[0], dy:dy + shape[1], dz:dz + shape[2]]
    for gap, cells in berths.items():
        local = cells - low
        if not blocked[local[:, 0], local[:, 1], local[:, 2]].any():
            return gap
    return None


if __name__ == "__main__":
    FIXTURE.write_text(fixture_text(), encoding="utf-8")
    print(FIXTURE)
