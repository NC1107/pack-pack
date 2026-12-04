"""Synthetic PPLOOK worlds for the steering tests: a dict of cells, a look generator, and a body that walks in it."""

from __future__ import annotations

import math

from agent_play.steer import Look

Cell = tuple[int, int, int]


class Grid:
    """Cell classes by absolute position; anything not set is `default`."""

    def __init__(self, default: str = "s") -> None:
        self.cells: dict[Cell, str] = {}
        self.default = default

    def fill(self, lo: Cell, hi: Cell, char: str) -> Grid:
        for x in range(lo[0], hi[0] + 1):
            for y in range(lo[1], hi[1] + 1):
                for z in range(lo[2], hi[2] + 1):
                    self.cells[(x, y, z)] = char
        return self

    def room(self, x0: int, x1: int, z0: int, z1: int, floor_y: int = -1, height: int = 3) -> Grid:
        self.fill((x0, floor_y, z0), (x1, floor_y, z1), "s")
        self.fill((x0, floor_y + 1, z0), (x1, floor_y + height, z1), "a")
        return self

    def at(self, cell: Cell) -> str:
        return self.cells.get(cell, self.default)

    def look(self, feet: Cell, radius: int = 6, frame: str = "world", ship: dict | None = None, eye_in_water: bool | None = None) -> Look:
        layers = []
        for dy in range(-radius, radius + 1):
            rows = ["".join(self.at((feet[0] + dx, feet[1] + dy, feet[2] + dz)) for dx in range(-radius, radius + 1))
                    for dz in range(-radius, radius + 1)]
            layers.append({"dy": dy, "rows": rows})
        wet = self.at((feet[0], feet[1] + 1, feet[2])) == "w" if eye_in_water is None else eye_in_water
        return Look.from_json({"tick": 1, "player": "Helmsman", "frame": frame, "ship": ship, "feet": list(feet),
                               "eye_in_water": wet, "radius": radius, "layers": layers, "notable": []})


class SimBody:
    """A body that moves one cell per 5 ticks along the held heading, blocked by anything not walkable, in a Grid."""

    def __init__(self, grid: Grid, feet: Cell, suited: bool = True, air: int = 300, ship: dict | None = None) -> None:
        self.grid, self.feet, self._suited, self.air = grid, feet, suited, air
        self.ship = ship
        self.frame = "ship" if ship else "world"
        self.holds: list[tuple[float, float, dict, int]] = []
        self.doors: list[Cell] = []
        self.leases: list[int] = []
        self.rescue_after: int | None = None
        self.frozen = False
        self.ghost_walls: set[Cell] = set()
        self.kept: tuple[str, ...] = ()

    def look(self, radius: int) -> Look:
        return self.grid.look(self.feet, radius, self.frame, self.ship)

    def hold(self, yaw: float, pitch: float, keys: dict, ticks: int, keep: tuple[str, ...] = ()) -> None:
        self.holds.append((yaw, pitch, dict(keys), ticks))
        self.kept = keep
        if self.frozen:
            return
        dx, dz = -math.sin(math.radians(yaw)), math.cos(math.radians(yaw))
        # The game carries a player on a little after the keys are let go, so even the shortest leg moves a block
        for _ in range(max(1, int(ticks * 0.2))):
            x, y, z = self.feet
            step = (round(dx), round(dz))
            if keys.get("jump") and not keys.get("sneak") and not keys.get("forward"):
                break
            if keys.get("forward") and keys.get("jump") and self.grid.at((x + step[0], y + 1, z + step[1])) in "ac" and self.grid.at((x + step[0], y, z + step[1])) == "s":
                self.feet = (x + step[0], y + 1, z + step[1])
                continue
            target = (x + step[0], y, z + step[1])
            if target not in self.ghost_walls and self.grid.at(target) in "acw" and self.grid.at((target[0], y + 1, target[2])) in "acw":
                self.feet = target
                if keys.get("jump") and self.grid.at(target) == "w":
                    self.feet = (target[0], y + 1, target[2]) if self.grid.at((target[0], y + 1, target[2])) in "aw" else target

    def open_door(self, look: Look, cell: Cell) -> None:
        self.doors.append(cell)
        x, y, z = cell
        for dy in (0, 1):
            if self.grid.at((x, y + dy, z)) == "d":
                self.grid.cells[(x, y + dy, z)] = "a"

    def release(self) -> None:
        self.kept = ()

    def rescued(self) -> bool:
        return self.rescue_after is not None and len(self.holds) >= self.rescue_after

    def suited(self) -> bool:
        return self._suited

    def air_ticks(self) -> int:
        return self.air

    def lease(self, ticks: int) -> None:
        self.leases.append(ticks)
