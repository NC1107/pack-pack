"""The game clock a headless flight is driven with: frozen, and moved forward a counted number of ticks.

`tick step` does not drive Sable reliably (the first step moved a ship partway, the second not at all), so
time only moves by `tick sprint`. Two of its quirks are handled here once:

- `tick sprint N` advances N + 1 ticks, so a request for T ticks sends T - 1. The one exception is the first
  sprint after a freeze, which advances only N; it is spent on a one tick priming sprint before the first advance.
- Its reply comes at once, and the sprint itself ends later with a console line, "Sprint completed".

After every sprint the clock is checked to be frozen again and to have moved exactly the requested number
of ticks by the game time, so a ship is never sampled while the world is still running or after a short step.
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass

from e2e.rcon import RconError

SPRINT_DONE = re.compile(r"Sprint completed")
GAME_TIME = re.compile(r"The time is (?P<ticks>-?\d+)")
FROZEN = re.compile(r"The game is frozen", re.IGNORECASE)
TPS = re.compile(r"Average time per tick: (?P<ms>[\d.]+)ms")
MIN_TICKS = 2
SPRINT_TIMEOUT_S = 300.0


class ClockError(RuntimeError):
    """The clock did something the harness cannot interpret a flight through: an infrastructure fault."""


@dataclass(frozen=True)
class ClockState:
    frozen: bool
    game_time: int


class Clock:
    def __init__(self, server):
        self.server = server
        self.ticks_advanced = 0
        self.primed = False

    def game_time(self) -> int:
        reply = self.server.rcon("time query gametime", resend=True)
        match = GAME_TIME.search(reply)
        if not match:
            raise ClockError(f"cannot read the game time from {reply!r}")
        return int(match["ticks"])

    def is_frozen(self) -> bool:
        return bool(FROZEN.search(self.server.rcon("tick query", resend=True)))

    def state(self) -> ClockState:
        return ClockState(self.is_frozen(), self.game_time())

    def freeze(self) -> None:
        self.server.rcon("tick freeze", resend=True)
        if not self.is_frozen():
            raise ClockError("tick freeze did not freeze the game")
        self.primed = False

    def unfreeze(self) -> None:
        self.server.rcon("tick unfreeze", resend=True)
        self.primed = False

    def advance(self, ticks: int, timeout: float = SPRINT_TIMEOUT_S) -> int:
        """Move a frozen game forward by exactly `ticks` ticks; return the game time reached."""
        if ticks < MIN_TICKS:
            raise ValueError(f"a sprint advances at least {MIN_TICKS} ticks, asked for {ticks}")
        if not self.primed:
            self.sprint(1, expect=(1, 2), timeout=timeout)
            self.primed = True
        return self.sprint(ticks - 1, expect=(ticks,), timeout=timeout)

    def sprint(self, argument: int, expect: tuple[int, ...], timeout: float) -> int:
        """Send `tick sprint argument`, wait for it to finish and check the ticks it moved against expect."""
        before = self.game_time()
        mark = self.server.mark()
        try:
            self.server.rcon(f"tick sprint {argument}")
        except RconError:
            # The connection dropped around the command, which may or may not have run: the console tells.
            self.server.warm_rcon()
        self.wait_sprint_done(mark, timeout)
        after = self.game_time()
        if not self.is_frozen():
            raise ClockError("the game was not frozen after the sprint")
        if after - before not in expect:
            raise ClockError(f"tick sprint {argument} moved the game time from {before} to {after}, "
                             f"expected {' or '.join(map(str, expect))} ticks")
        self.ticks_advanced += after - before
        return after

    def wait_sprint_done(self, mark: int, timeout: float) -> None:
        deadline = time.monotonic() + timeout
        while not SPRINT_DONE.search(self.server.log_since(mark)):
            if self.server.proc is not None and self.server.proc.poll() is not None:
                raise ClockError("the server exited during a sprint")
            if time.monotonic() >= deadline:
                raise ClockError(f"no 'Sprint completed' within {timeout:.0f}s")
            time.sleep(0.02)

    def advance_seconds(self, seconds: float, chunk_ticks: int = 20) -> int:
        """Advance whole chunks of at most chunk_ticks until `seconds` of game time have passed; return ticks moved."""
        total = round(seconds * 20)
        done = 0
        while done < total:
            step = min(chunk_ticks, total - done)
            if step < MIN_TICKS:
                step = MIN_TICKS
            self.advance(step)
            done += step
        return done
