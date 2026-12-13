"""A vanilla forceload window that travels with a ship.

With no player near, a server stops ticking the ship's plot block entities a few hundred ticks after
it starts unless the world chunks around the ship are vanilla-forceloaded; Sable's own forceload does
not help. In real play a player supplies this, so every headless moving-ship test keeps a window around
the ship and ahead of it along its path, and gives it back when it is done.
"""

from __future__ import annotations

import math
import re
import time
from dataclasses import dataclass, field

from e2e import helmsim

Chunk = tuple[int, int]
Rect = tuple[int, int, int, int]  # min chunk x, min chunk z, max chunk x, max chunk z, all inclusive

LOADED = re.compile(r"Test passed", re.IGNORECASE)
SAMPLE_STEP = 8.0
UNLOADED_WAIT_S = 30.0
# The window is moved once the ship has gone this far from where it was last placed (ship.Flight.follow).
FOLLOW_STEP = 24.0
CHUNK = 16.0


def reach(consts: helmsim.Constants | None = None) -> float:
    """How far the window must extend from the ship's pose along its path, in either direction: the helm's farthest
    look-ahead measured from the leading end (the hull's length from the pose point at the worst), plus the distance
    the ship may go before the window is moved, plus a chunk. A window shorter than this lets the governor's
    look-ahead run into chunks that are not loaded, and the helm brakes for `unloaded`: a fault of the harness."""
    consts = consts or helmsim.load_constants()
    hull = max(consts.hull.bow, consts.hull.stern)
    return consts.governor.lookahead_max + hull + FOLLOW_STEP + CHUNK


def turn_reach(consts: helmsim.Constants | None = None) -> float:
    """How far round the ship the window must hold chunks, whatever its heading: the helm's look-ahead measured from
    the leading end. A ship that turns looks along a heading the window was not laid for until the next move of it."""
    consts = consts or helmsim.load_constants()
    return consts.governor.lookahead_max + max(consts.hull.bow, consts.hull.stern)


def chunk_of(x: float, z: float) -> Chunk:
    return math.floor(x) >> 4, math.floor(z) >> 4


def window(pos: tuple[float, float], direction: tuple[float, float], behind: float, ahead: float,
           half_width: float, around: float = 0.0) -> set[Chunk]:
    """Every chunk within half_width blocks of the line from `behind` blocks back to `ahead` blocks along direction, and
    every chunk within `around` blocks of the position."""
    length = math.hypot(*direction)
    ux, uz = (direction[0] / length, direction[1] / length) if length > 1e-9 else (1.0, 0.0)
    chunks: set[Chunk] = set()
    steps = max(1, math.ceil((behind + ahead) / SAMPLE_STEP))
    for i in range(steps + 1):
        along = -behind + (behind + ahead) * i / steps
        cx, cz = pos[0] + ux * along, pos[1] + uz * along
        low, high = chunk_of(cx - half_width, cz - half_width), chunk_of(cx + half_width, cz + half_width)
        chunks.update((x, z) for x in range(low[0], high[0] + 1) for z in range(low[1], high[1] + 1))
    if around > 0:
        low, high = chunk_of(pos[0] - around, pos[1] - around), chunk_of(pos[0] + around, pos[1] + around)
        chunks.update((x, z) for x in range(low[0], high[0] + 1) for z in range(low[1], high[1] + 1)
                      if math.dist((x * 16 + 8, z * 16 + 8), pos) <= around + CHUNK)
    return chunks


def rectangles(chunks: set[Chunk]) -> list[Rect]:
    """Cover a set of chunks with rectangles: runs along x per row, then rows with the same run merged."""
    rows: dict[int, list[tuple[int, int]]] = {}
    for cz in sorted({z for _, z in chunks}):
        xs = sorted(x for x, z in chunks if z == cz)
        runs, start = [], xs[0]
        for previous, current in zip(xs, xs[1:], strict=False):
            if current != previous + 1:
                runs.append((start, previous))
                start = current
        rows[cz] = [*runs, (start, xs[-1])]
    rects: list[Rect] = []
    open_rects: dict[tuple[int, int], Rect] = {}
    for cz in sorted(rows):
        seen = set()
        for run in rows[cz]:
            seen.add(run)
            if run in open_rects and open_rects[run][3] == cz - 1:
                low = open_rects[run]
                open_rects[run] = (low[0], low[1], low[2], cz)
            else:
                if run in open_rects:
                    rects.append(open_rects.pop(run))
                open_rects[run] = (run[0], cz, run[1], cz)
        for run in [r for r in open_rects if r not in seen]:
            rects.append(open_rects.pop(run))
    rects.extend(open_rects.values())
    return rects


def command(verb: str, rect: Rect) -> str:
    """`forceload add|remove x1 z1 x2 z2` for a chunk rectangle, in block coordinates."""
    x0, z0, x1, z1 = rect
    return f"forceload {verb} {x0 * 16} {z0 * 16} {x1 * 16 + 15} {z1 * 16 + 15}"


@dataclass
class Corridor:
    """Keeps a forceload window around a ship and ahead of it, and removes exactly what it added."""

    server: object
    behind: float = field(default_factory=reach)
    ahead: float = field(default_factory=reach)
    half_width: float = 40.0
    around: float = field(default_factory=turn_reach)
    held: set[Chunk] = field(default_factory=set)
    commands: list[str] = field(default_factory=list)

    def follow(self, pos: tuple[float, float, float], direction: tuple[float, float], clock=None,
               wait: bool = True) -> None:
        """Move the window to the ship's position and heading; return once the new chunks are loaded."""
        wanted = window((pos[0], pos[2]), direction, self.behind, self.ahead, self.half_width, self.around)
        self.change(wanted - self.held, self.held - wanted)
        if wait:
            self.wait_loaded(wanted, clock)

    def change(self, add: set[Chunk], remove: set[Chunk]) -> None:
        for chunks, verb in ((add, "add"), (remove, "remove")):
            if chunks:
                for rect in rectangles(chunks):
                    self.send(command(verb, rect))
        self.held = (self.held | add) - remove

    def send(self, text: str) -> None:
        self.commands.append(text)
        self.server.rcon(text, resend=True)

    def is_loaded(self, chunk: Chunk) -> bool:
        reply = self.server.rcon(f"execute if loaded {chunk[0] * 16 + 8} 0 {chunk[1] * 16 + 8}", resend=True)
        return bool(LOADED.search(reply))

    def wait_loaded(self, chunks: set[Chunk], clock=None, timeout: float = UNLOADED_WAIT_S) -> None:
        """Every chunk of the window loaded. A frozen game loads chunks only as it ticks, so nudge it when asked."""
        deadline = time.monotonic() + timeout
        pending = sorted(chunks)
        while pending:
            pending = [chunk for chunk in pending if not self.is_loaded(chunk)]
            if not pending:
                return
            if time.monotonic() >= deadline:
                raise TimeoutError(f"{len(pending)} forceloaded chunk(s) never loaded, first {pending[0]}")
            if clock is not None:
                clock.advance(2)
            else:
                time.sleep(0.2)

    def release(self) -> None:
        if self.held:
            self.change(set(), set(self.held))
