"""Steering: `goto` over the server's block grid, for the places MCPFabric's own pathfinder cannot walk.

The server prints the cells around the player (`/packpack agent look`, one PPLOOK line) in the player's own frame: the
world, or the ship's local coordinates when the player stands on a Sable ship. This module plans a local A* over that
grid, turns the first stretch of the path into held keys for 10 to 20 ticks, looks again, and repeats. Targets stay in
the frame they were given in, so a moving ship does not invalidate the plan.
"""

from __future__ import annotations

import heapq
import json
import math
import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Protocol

Cell = tuple[int, int, int]
LINE = re.compile(r"PPLOOK (?P<json>\{.*\})\s*$", re.MULTILINE)
AIR, WATER, SOLID, DOOR, CLIMB, DANGER, UNLOADED = "a", "w", "s", "d", "c", "x", "?"
FREE_TO_WALK = AIR + DOOR + CLIMB
FREE_TO_SWIM = AIR + WATER + DOOR + CLIMB
WALK_BLOCKS_PER_TICK = 0.2
SWIM_BLOCKS_PER_TICK = 0.1
# Measured live on the sub's hatch ladder: 2.5 blocks up in 20 ticks holding forward into the wall; let go, a player
# slides back down about as fast.
CLIMB_BLOCKS_PER_TICK = 0.12
SLIDE_BLOCKS_PER_TICK = 0.15
MAX_CLIMB_TICKS = 60
CLIMB_OFF_TICKS = 16
DOOR_TRIES = 2
MIN_TICKS, MAX_TICKS = 4, 20
DOOR_COST = 6.0
STUCK_LIMIT = 3
LOW_AIR_TICKS = 80
PLAN_BUDGET = 6000
MOVES = ((1, 0), (-1, 0), (0, 1), (0, -1))


class SteerError(RuntimeError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code, self.message = code, message


@dataclass(frozen=True)
class Look:
    """One PPLOOK answer, indexed by offsets from the feet cell."""

    tick: int
    player: str
    frame: str
    ship: dict | None
    feet: Cell
    eye_in_water: bool
    radius: int
    layers: dict[int, list[str]]
    notable: list[dict] = field(default_factory=list)

    @classmethod
    def from_json(cls, raw: dict) -> Look:
        layers = {int(layer["dy"]): list(layer["rows"]) for layer in raw["layers"]}
        return cls(tick=int(raw["tick"]), player=raw["player"], frame=raw["frame"], ship=raw.get("ship"),
                   feet=tuple(int(v) for v in raw["feet"]), eye_in_water=bool(raw["eye_in_water"]),
                   radius=int(raw["radius"]), layers=layers, notable=list(raw.get("notable", [])))

    @classmethod
    def from_text(cls, text: str) -> Look:
        """From a command reply or a log line: the JSON object in it."""
        hit = LINE.search(text)
        start = text.find("{")
        if hit is None and start < 0:
            raise SteerError("no_look", f"no PPLOOK JSON in {text[:120]!r}")
        return cls.from_json(json.loads(hit["json"] if hit else text[start:]))

    def cell(self, dx: int, dy: int, dz: int) -> str:
        """The class of the cell at an offset from the feet, '?' outside the grid."""
        r = self.radius
        if not (-r <= dx <= r and -r <= dy <= r and -r <= dz <= r):
            return UNLOADED
        rows = self.layers.get(dy)
        if rows is None:
            return UNLOADED
        try:
            return rows[dz + r][dx + r]
        except IndexError:
            return UNLOADED

    def absolute(self, offset: Cell) -> Cell:
        return (self.feet[0] + offset[0], self.feet[1] + offset[1], self.feet[2] + offset[2])

    def offset_of(self, point: Cell) -> Cell:
        return (point[0] - self.feet[0], point[1] - self.feet[1], point[2] - self.feet[2])

    def render(self, dy: int = 0) -> str:
        return "\n".join(self.layers.get(dy, []))


# ---- the planner ----------------------------------------------------------------------------------------------------

@dataclass
class Plan:
    cells: list[Cell]
    complete: bool
    mode: str
    cost: float

    @property
    def wet(self) -> bool:
        return self.mode == "swim"


def _standable(look: Look, p: Cell) -> bool:
    here, head = look.cell(*p), look.cell(p[0], p[1] + 1, p[2])
    if here not in FREE_TO_WALK or head not in FREE_TO_WALK:
        return False
    return look.cell(p[0], p[1] - 1, p[2]) == SOLID or here == CLIMB


def _step_cost(look: Look, p: Cell) -> float:
    return DOOR_COST if DOOR in (look.cell(*p), look.cell(p[0], p[1] + 1, p[2])) else 0.0


def _walk_neighbours(look: Look, p: Cell):
    x, y, z = p
    for dx, dz in MOVES:
        flat = (x + dx, y, z + dz)
        if _standable(look, flat):
            yield flat, 1.0 + _step_cost(look, flat)
            continue
        up = (x + dx, y + 1, z + dz)
        if _standable(look, up) and look.cell(x, y + 2, z) in FREE_TO_WALK:
            yield up, 2.0 + _step_cost(look, up)
            continue
        for drop in (1, 2):
            down = (x + dx, y - drop, z + dz)
            if all(look.cell(x + dx, y - k, z + dz) in FREE_TO_WALK and look.cell(x + dx, y - k + 1, z + dz) in FREE_TO_WALK
                   for k in range(drop)) and _standable(look, down):
                yield down, 1.5 + drop + _step_cost(look, down)
                break
    if look.cell(*p) == CLIMB:
        for dy in (1, -1):
            if look.cell(x, y + dy, z) in AIR + CLIMB + DOOR:
                yield (x, y + dy, z), 2.0


def _swim_neighbours(look: Look, p: Cell):
    x, y, z = p
    for dx, dy, dz in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)):
        q = (x + dx, y + dy, z + dz)
        cell = look.cell(*q)
        if cell in FREE_TO_SWIM:
            yield q, 1.0 + (DOOR_COST if cell == DOOR else 0.0)


def _distance(a: Cell, b: tuple[float, float, float]) -> float:
    return math.dist(a, b)


def plan(look: Look, target: Cell, reach: float = 2.0, mode: str = "walk", blocked: frozenset[Cell] = frozenset()) -> Plan | None:
    """The cheapest path from the feet cell toward a target given as an offset from the feet.

    Complete when it ends within `reach` of the target; otherwise the path to the explored cell nearest the target, so a
    target past the grid still gets a first stretch. None when nothing but the start is reachable. `blocked` are offsets
    the player has already walked into and not got through, which the grid does not show (a ladder's thin side)."""
    neighbours = _walk_neighbours if mode == "walk" else _swim_neighbours
    start: Cell = (0, 0, 0)
    best: dict[Cell, float] = {start: 0.0}
    came: dict[Cell, Cell] = {}
    frontier: list[tuple[float, float, Cell]] = [(_distance(start, target), 0.0, start)]
    nearest = (_distance(start, target), 0.0, start)
    closed: set[Cell] = set()
    for _ in range(PLAN_BUDGET):
        if not frontier:
            break
        _, cost, node = heapq.heappop(frontier)
        if node in closed:
            continue
        closed.add(node)
        gap = _distance(node, target)
        if (gap, cost) < nearest[:2]:
            nearest = (gap, cost, node)
        if gap <= reach:
            return Plan(_rebuild(came, node), True, mode, cost)
        for nxt, step in neighbours(look, node):
            if nxt in blocked:
                continue
            total = cost + step
            if total < best.get(nxt, math.inf):
                best[nxt] = total
                came[nxt] = node
                heapq.heappush(frontier, (total + _distance(nxt, target), total, nxt))
    gap, cost, node = nearest
    return Plan(_rebuild(came, node), False, mode, cost) if node != start else None


def _rebuild(came: dict[Cell, Cell], node: Cell) -> list[Cell]:
    path = [node]
    while node in came:
        node = came[node]
        path.append(node)
    return path[::-1]


# ---- from a path to held keys ---------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Leg:
    """One batch of input: look toward `heading`, hold the keys for `ticks`, or open the door in `door` first."""

    heading: tuple[int, int, int]
    cells: int
    ticks: int
    jump: bool
    door: Cell | None
    climbing: int = 0
    swim: bool = False
    keep: tuple[str, ...] = ()


def first_leg(look: Look, path: list[Cell], swim: bool = False) -> Leg | None:
    """The first stretch of a path as one leg: straight, at most 20 ticks long, ending before a door or a vertical change."""
    if len(path) < 2:
        return None
    first = path[1]
    delta = (first[0] - path[0][0], first[1] - path[0][1], first[2] - path[0][2])
    if DOOR in (look.cell(*first), look.cell(first[0], first[1] + 1, first[2])):
        return Leg(delta, 1, MIN_TICKS, False, first if look.cell(*first) == DOOR else (first[0], first[1] + 1, first[2]))
    if not swim and look.cell(*path[0]) == CLIMB and delta[1] != 0:
        return _climb_leg(look, path, delta)
    if not swim and delta[1] > 0:
        return Leg((delta[0], 0, delta[2]), 1, 8, True, None)
    cells = 1
    max_cells = max(1, int(MAX_TICKS * (SWIM_BLOCKS_PER_TICK if swim else WALK_BLOCKS_PER_TICK)))
    for here, there in zip(path[1:], path[2:], strict=False):
        step = (there[0] - here[0], there[1] - here[1], there[2] - here[2])
        if step != delta or cells >= max_cells or DOOR in (look.cell(*there), look.cell(there[0], there[1] + 1, there[2])):
            break
        cells += 1
    speed = SWIM_BLOCKS_PER_TICK if swim else WALK_BLOCKS_PER_TICK
    # A player keeps sliding a little after the keys are let go: held a tick per 0.2 blocks plus one, a one-block step
    # ran two blocks live and a goto with a tight reach bounced either side of its cell until it timed out. A drop
    # still needs the longer hold: the short one stopped on the rim of the sub's hatch instead of carrying over it.
    ticks = min(MAX_TICKS, max(MIN_TICKS, math.ceil(cells / speed) + (1 if delta[1] < 0 else -1)))
    return Leg(delta, cells, ticks, False, None, swim=swim)


def _vertical_run(path: list[Cell], dy: int) -> int:
    run = 0
    for here, there in zip(path, path[1:], strict=False):
        if (there[0] - here[0], there[1] - here[1], there[2] - here[2]) != (0, dy, 0):
            break
        run += 1
    return run


def _climb_leg(look: Look, path: list[Cell], delta: Cell) -> Leg:
    """A ladder only climbs while the player pushes into a wall, and slides back down as soon as the keys are let go, so
    a climb is one leg up the whole run, facing a wall beside the ladder, with sneak left held to hang on at the top
    until the next leg steps off. Forward with sneak still climbs, so going down holds nothing at all."""
    if delta[1] < 0:
        cells = _vertical_run(path, -1)
        return Leg((0, -1, 0), cells, math.ceil(cells / SLIDE_BLOCKS_PER_TICK) + 2, False, None, climbing=-1)
    if delta[0] or delta[2]:
        return Leg((delta[0], 0, delta[2]), 1, CLIMB_OFF_TICKS, False, None, climbing=1, keep=("sneak",))
    cells = _vertical_run(path, 1)
    after = path[cells + 1] if len(path) > cells + 1 else None
    exit_side = (after[0] - path[cells][0], after[2] - path[cells][2]) if after else None
    x, y, z = path[0]
    walls = [d for d in ([exit_side] if exit_side else []) + list(MOVES) if look.cell(x + d[0], y, z + d[1]) == SOLID]
    side = walls[0] if walls else (exit_side or MOVES[0])
    ticks = min(MAX_CLIMB_TICKS, math.ceil(cells / CLIMB_BLOCKS_PER_TICK) + 3)
    return Leg((side[0], 0, side[1]), cells, ticks, False, None, climbing=1, keep=("sneak",))


def rotate(quat: list[float], vector: tuple[float, float, float]) -> tuple[float, float, float]:
    """A vector turned by a unit quaternion (x, y, z, w)."""
    qx, qy, qz, qw = quat
    vx, vy, vz = vector
    tx, ty, tz = (2 * (qy * vz - qz * vy), 2 * (qz * vx - qx * vz), 2 * (qx * vy - qy * vx))
    return (vx + qw * tx + (qy * tz - qz * ty), vy + qw * ty + (qz * tx - qx * tz), vz + qw * tz + (qx * ty - qy * tx))


def ship_to_world_direction(look: Look, vector: tuple[float, float, float]) -> tuple[float, float, float]:
    if look.frame == "ship" and look.ship:
        return rotate(look.ship["pose"]["quat"], vector)
    return vector


def yaw_pitch(vector: tuple[float, float, float]) -> tuple[float, float]:
    """Minecraft's yaw (0 faces +z, 90 faces -x) and pitch (negative looks up) for a direction."""
    x, y, z = vector
    return math.degrees(math.atan2(-x, z)), -math.degrees(math.atan2(y, math.hypot(x, z)))


def leg_input(leg: Leg) -> dict[str, bool]:
    keys = {"forward": True, "jump": leg.jump}
    if leg.swim:
        keys["jump"] = leg.heading[1] > 0
        keys["sneak"] = leg.heading[1] < 0
    if leg.climbing:
        keys = {"forward": True, "sneak": True} if leg.climbing > 0 else {"forward": False}
    return keys


# ---- the loop --------------------------------------------------------------------------------------------------------

class Body(Protocol):
    """What the steering loop needs of the session: eyes, hands, and the watchdog's word."""

    def look(self, radius: int) -> Look: ...
    def hold(self, yaw: float, pitch: float, keys: dict[str, bool], ticks: int, keep: tuple[str, ...] = ()) -> None: ...
    def release(self) -> None: ...
    def open_door(self, look: Look, cell: Cell) -> None: ...
    def rescued(self) -> bool: ...
    def suited(self) -> bool: ...
    def air_ticks(self) -> int: ...
    def lease(self, ticks: int) -> None: ...


@dataclass
class Result:
    ok: bool
    code: str
    message: str = ""
    iterations: int = 0
    feet: Cell | None = None
    frame: str = ""

    def as_dict(self) -> dict:
        return {"ok": self.ok, "code": self.code, "message": self.message, "iterations": self.iterations,
                "feet": list(self.feet) if self.feet else None, "frame": self.frame}


class Steering:
    def __init__(self, body: Body, radius: int = 6, clock: Callable[[], float] = time.monotonic) -> None:
        self.body = body
        self.radius = radius
        self.clock = clock

    def goto(self, target: tuple[float, float, float], reach: float = 2.0, timeout_s: float = 30.0,
             frame: str | None = None) -> Result:
        """Walk (or swim, suited) to within `reach` of a target given in the frame the player stands in now."""
        try:
            return self._steer(target, reach, timeout_s, frame)
        finally:
            self.body.release()

    def _steer(self, target: tuple[float, float, float], reach: float, timeout_s: float, frame: str | None) -> Result:
        deadline = self.clock() + timeout_s
        goal = tuple(math.floor(v) for v in target)
        look = self.body.look(self.radius)
        frame = frame or look.frame
        stalled, iterations = 0, 0
        door_tries: dict[Cell, int] = {}
        blocked: set[Cell] = set()
        while True:
            if self.body.rescued():
                return Result(False, "rescued", "the server's watchdog acted; stop and look around", iterations, look.feet, look.frame)
            if look.frame != frame:
                return Result(False, "frame_changed", f"the player is now in the {look.frame} frame, the target was in {frame}",
                              iterations, look.feet, look.frame)
            offset = look.offset_of(goal)
            if math.dist((0, 0, 0), offset) <= reach:
                return Result(True, "reached", "", iterations, look.feet, look.frame)
            if self.clock() >= deadline:
                return Result(False, "timeout", "ran out of time", iterations, look.feet, look.frame)
            chosen = self._choose(look, offset, reach, frozenset(look.offset_of(cell) for cell in blocked))
            if isinstance(chosen, Result):
                chosen.iterations, chosen.feet, chosen.frame = iterations, look.feet, look.frame
                return chosen
            leg = first_leg(look, chosen.cells, swim=chosen.wet)
            if leg is None:
                return Result(False, "no_progress", "the plan has no first step", iterations, look.feet, look.frame)
            if chosen.wet and self.body.air_ticks() < LOW_AIR_TICKS:
                return Result(False, "low_air", "the air is low; surface or return to the sub", iterations, look.feet, look.frame)
            if leg.door is not None:
                spot = look.absolute(leg.door)
                door_tries[spot] = door_tries.get(spot, 0) + 1
                if door_tries[spot] > DOOR_TRIES:
                    return Result(False, "door_stuck", f"the door at {list(spot)} did not open", iterations, look.feet, look.frame)
            self._execute(look, leg)
            iterations += 1
            after = self.body.look(self.radius)
            didnt_move = after.feet == look.feet and leg.door is None
            # A ladder can leave the feet in the same cell after a leg (still short of the top), which is not a thin wall
            if didnt_move and not leg.climbing:
                blocked.add(look.absolute(chosen.cells[1]))
            stalled = stalled + 1 if didnt_move else 0
            if stalled >= STUCK_LIMIT:
                return Result(False, "stuck", "three legs in a row did not move the player", iterations, after.feet, after.frame)
            look = after

    def _choose(self, look: Look, offset: Cell, reach: float, blocked: frozenset[Cell] = frozenset()) -> Plan | Result:
        wet_here = look.eye_in_water or look.cell(0, 0, 0) == WATER
        walk = None if wet_here else plan(look, offset, reach, "walk", blocked)
        if walk and walk.complete:
            chosen = walk
        else:
            swim = plan(look, offset, reach, "swim", blocked)
            chosen = swim if swim and (swim.complete or wet_here or walk is None) else walk
        if chosen is None:
            return Result(False, "no_path", "the grid around the player has no way toward the target")
        if (chosen.wet or wet_here) and not self.body.suited():
            return Result(False, "no_suit", "the way is under water and the diving suit and a backtank are not on")
        return chosen

    def _execute(self, look: Look, leg: Leg) -> None:
        if leg.door is not None:
            self.body.open_door(look, look.absolute(leg.door))
            return
        yaw, pitch = yaw_pitch(ship_to_world_direction(look, tuple(float(v) for v in leg.heading)))
        if not leg.swim:
            pitch = 0.0 if not leg.climbing else -30.0 * leg.climbing
        self.body.lease(leg.ticks + 30)
        self.body.hold(yaw, pitch, leg_input(leg), leg.ticks, leg.keep)
