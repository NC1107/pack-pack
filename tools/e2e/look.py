"""What the agent play harness reads from the server: the PPLOOK and PPFAIR lines of the tweaks mod, and what a test asks of them.

`/packpack agent look <player> [radius]` (the mod's `AgentLook`) prints the blocks around a tagged player's feet as one
`PPLOOK {json}` line, in the frame the player is in: the world's, or a Sable ship's own, where its blocks are in the plot.
`/packpack agent fair on` (`AgentFair`) cancels every command a tagged player sends and logs one `PPFAIR {json}` line for
each. Both are test tools like the agent rescue (see docs/testing.md, "The agent rescue") and exist only on a server started
with the agent rescue switched on. This module reads the lines back with no game.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass

Cell = tuple[int, int, int]
LOOK_LINE = re.compile(r"PPLOOK (?P<json>\{.*\})\s*$")
FAIR_LINE = re.compile(r"PPFAIR (?P<json>\{.*\})\s*$")
WORLD = "world"
SHIP = "ship"
AIR = "a"
WATER = "w"
SOLID = "s"
DOOR = "d"
CLIMBABLE = "c"
DANGER = "x"
UNLOADED = "?"
MAX_RADIUS = 8
DEFAULT_RADIUS = 4


@dataclass(frozen=True)
class Look:
    tick: int
    player: str
    frame: str
    ship: str | None
    ship_pos: tuple[float, ...]
    ship_quat: tuple[float, ...]
    feet: Cell
    eye_in_water: bool
    radius: int
    layers: dict[int, tuple[str, ...]]
    legend: dict[str, str]
    notable: tuple[tuple[str, Cell], ...]

    @property
    def on_ship(self) -> bool:
        return self.frame == SHIP

    def offset(self, dx: int, dy: int, dz: int) -> str:
        """The character of the cell at an offset from the feet: layers run by dy, rows by dz and characters by dx."""
        if max(abs(dx), abs(dy), abs(dz)) > self.radius:
            raise IndexError(f"offset {(dx, dy, dz)} is outside the radius {self.radius}")
        return self.layers[dy][dz + self.radius][dx + self.radius]

    def cell(self, at: Cell) -> str:
        """The character of a cell given in the look's frame, or the unloaded one when it is outside the grid."""
        dx, dy, dz = (at[i] - self.feet[i] for i in range(3))
        if max(abs(dx), abs(dy), abs(dz)) > self.radius:
            return UNLOADED
        return self.offset(dx, dy, dz)

    def named(self, block: str) -> list[Cell]:
        return [at for name, at in self.notable if name == block]


@dataclass(frozen=True)
class Refusal:
    tick: int
    player: str
    command: str


def parse_look_line(line: str) -> Look | None:
    """One look from a log line, or None for a line that is not a PPLOOK line."""
    hit = LOOK_LINE.search(line)
    if not hit:
        return None
    return from_json(json.loads(hit["json"]))


def from_json(raw: dict) -> Look:
    ship = raw["ship"]
    pose = ship["pose"] if ship else {"pos": [], "quat": []}
    return Look(
        tick=int(raw["tick"]), player=raw["player"], frame=raw["frame"], ship=ship["id"] if ship else None,
        ship_pos=tuple(pose["pos"]), ship_quat=tuple(pose["quat"]), feet=tuple(raw["feet"]), eye_in_water=bool(raw["eye_in_water"]),
        radius=int(raw["radius"]), layers={int(layer["dy"]): tuple(layer["rows"]) for layer in raw["layers"]},
        legend=dict(raw["legend"]), notable=tuple((entry["id"], tuple(entry["at"])) for entry in raw["notable"]))


def parse_looks(log: str, player: str | None = None) -> list[Look]:
    """The PPLOOK lines in a slice of the server log, in the order they were logged, for one player or for all."""
    looks = [look for line in log.splitlines() if (look := parse_look_line(line))]
    return [look for look in looks if player is None or look.player == player]


def parse_fair_line(line: str) -> Refusal | None:
    hit = FAIR_LINE.search(line)
    if not hit:
        return None
    raw = json.loads(hit["json"])
    return Refusal(tick=int(raw["tick"]), player=raw["player"], command=raw["command"])


def parse_refusals(log: str, player: str | None = None) -> list[Refusal]:
    """The commands fair mode cancelled in a slice of the server log, in the order they were logged."""
    refusals = [refusal for line in log.splitlines() if (refusal := parse_fair_line(line))]
    return [refusal for refusal in refusals if player is None or refusal.player == player]


def judge_grid(look: Look) -> tuple[bool, str]:
    """Whether the grid has the shape the contract says: 2r+1 layers from -r, each 2r+1 rows of 2r+1 characters of the legend."""
    width = 2 * look.radius + 1
    if sorted(look.layers) != list(range(-look.radius, look.radius + 1)):
        return False, f"layers {sorted(look.layers)} for radius {look.radius}"
    for dy, rows in look.layers.items():
        if len(rows) != width or any(len(row) != width for row in rows):
            return False, f"layer {dy} is not {width} by {width}"
        stray = {char for row in rows for char in row} - set(look.legend)
        if stray:
            return False, f"layer {dy} has characters {sorted(stray)} the legend does not name"
    return True, f"{width} layers of {width} by {width}"


def judge_cells(look: Look, cells: list[Cell], char: str) -> tuple[bool, str]:
    """Whether every cell, given in the look's frame, reads as this character."""
    wrong = {at: look.cell(at) for at in cells if look.cell(at) != char}
    return (not wrong), (f"{len(cells)} cells are {char!r}" if not wrong else f"not {char!r}: {dict(list(wrong.items())[:4])}")


def judge_notable(look: Look, block: str, at: Cell) -> tuple[bool, str]:
    """Whether the block is listed as notable at exactly this cell of the look's frame."""
    found = look.named(block)
    return (at in found), f"{block} at {at}" if at in found else f"{block} listed at {found}, wanted {at}"


def judge_frame(look: Look, frame: str) -> tuple[bool, str]:
    if look.frame != frame:
        return False, f"frame {look.frame}, wanted {frame}"
    if (frame == SHIP) != (look.ship is not None):
        return False, f"frame {look.frame} with ship {look.ship}"
    return True, f"frame {look.frame}" + (f" of ship {look.ship}" if look.ship else "")


def judge_cancelled(refusals: list[Refusal], command: str) -> tuple[bool, str]:
    """Whether fair mode logged this command, typed in chat with or without its leading slash, as cancelled."""
    wanted = command.lstrip("/")
    seen = [refusal.command for refusal in refusals]
    return (wanted in seen), f"cancelled {seen}" if wanted in seen else f"cancelled {seen}, wanted {wanted!r}"
