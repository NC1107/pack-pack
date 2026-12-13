"""The agent rescue's record: the PPRESCUE lines the mod's `AgentRescue` writes to the server log, and what a test asks of them.

The rescue is a test tool (see docs/testing.md, "The agent rescue"). It acts for players carrying the scoreboard tag
`packpack_agent` on a server started with `-Dpackpack.agentRescue=true`, which `server.jvm_args` sets and the shipped pack
never does. Every trigger and every action is one log line, `PPRESCUE {json}`, and this module reads them back with no game.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass

TAG = "packpack_agent"
PROPERTY = "packpack.agentRescue"
MODES = ("act", "observe_only")
TRIGGERS = ("void", "pressure", "depth", "air", "health", "stuck")
LINE = re.compile(r"PPRESCUE (?P<json>\{.*\})\s*$")
NONE = "none"
CABIN_SPOT = re.compile(r"respawned in the sea: moved into the cabin of the launched sub at \(([-\d.eE]+), ([-\d.eE]+), ([-\d.eE]+)\)")
DOME_SPOT = re.compile(r"respawned in the sea .*moved to a dome at BlockPos\{x=(-?\d+), y=(-?\d+), z=(-?\d+)\}")


@dataclass(frozen=True)
class RescueEvent:
    tick: int
    player: str
    mode: str
    trigger: str
    action: str
    pos: tuple[float, ...]
    depth: float
    air: int
    health: float
    sealed: bool
    vehicle: str
    ship: str
    anchor: str
    anchor_ship: str
    dest: tuple[float, ...]
    detail: str

    @property
    def on_ship(self) -> bool:
        return self.ship != NONE


def parse_line(line: str) -> RescueEvent | None:
    """One event from a log line, or None for a line that is not a PPRESCUE line."""
    hit = LINE.search(line)
    if not hit:
        return None
    raw = json.loads(hit["json"])
    return RescueEvent(
        tick=int(raw["tick"]), player=raw["player"], mode=raw["mode"], trigger=raw["trigger"], action=raw["action"],
        pos=tuple(raw["pos"]), depth=float(raw["depth"]), air=int(raw["air"]), health=float(raw["health"]),
        sealed=bool(raw["sealed"]), vehicle=raw["vehicle"], ship=raw["ship"], anchor=raw["anchor"],
        anchor_ship=raw["anchor_ship"], dest=tuple(raw["dest"]), detail=raw["detail"])


def parse_events(log: str, player: str | None = None) -> list[RescueEvent]:
    """The PPRESCUE events in a slice of the server log, in the order they were logged, for one player or for all."""
    events = [event for line in log.splitlines() if (event := parse_line(line))]
    return [event for event in events if player is None or event.player == player]


def triggered(events: list[RescueEvent]) -> set[str]:
    """The triggers that fired: the lines that say a trigger became active, in either mode."""
    return {event.trigger for event in events if event.action in ("trigger", "observe_only")}


def actions(events: list[RescueEvent]) -> list[str]:
    return [event.action for event in events]


def teleports(events: list[RescueEvent]) -> list[RescueEvent]:
    return [event for event in events if event.action == "teleport"]


def died(events: list[RescueEvent]) -> bool:
    return any(event.action == "died" for event in events)


def silent(events: list[RescueEvent]) -> bool:
    """No line at all: what a player with no trigger gets."""
    return not events


def judge_rescued(events: list[RescueEvent], trigger: str | None = None) -> tuple[bool, str]:
    """Whether the log shows a rescue: a trigger, a warning, a teleport to an anchor and no death. Says why not when it does not."""
    if died(events):
        return False, "the player died: " + "; ".join(f"{e.action} {e.trigger} at tick {e.tick}" for e in events if e.action == "died")
    if not triggered(events):
        return False, "no trigger fired"
    if trigger is not None and trigger not in triggered(events):
        return False, f"{trigger} did not fire, {sorted(triggered(events))} did"
    moved = teleports(events)
    if not moved:
        refused = [e.action for e in events if e.action in ("no_safe_anchor", "capped")]
        return False, f"no teleport ({', '.join(refused) or 'no action line'})"
    return True, f"{moved[0].trigger}: moved to {moved[0].anchor} at {moved[0].dest}"


def judge_observed(events: list[RescueEvent]) -> tuple[bool, str]:
    """Whether observe_only recorded the danger and did nothing about it: observe lines in that mode, and no action of the ladder."""
    if not events or not any(e.action == "observe_only" for e in events):
        return False, "no observe_only line"
    if any(e.mode != "observe_only" for e in events):
        return False, f"lines in another mode: {sorted({e.mode for e in events})}"
    done = [e.action for e in events if e.action in ("warn", "refill_air", "teleport", "no_safe_anchor", "capped")]
    return (not done), f"actions taken {done}" if done else "recorded, nothing done"


def judge_left_alone(events: list[RescueEvent]) -> tuple[bool, str]:
    """Whether the rescue did nothing to a player who was safe: no trigger and no action of any kind."""
    if not events:
        return True, "no PPRESCUE line"
    return False, "lines: " + "; ".join(f"{e.action} {e.trigger} at tick {e.tick}" for e in events)


def respawns(events: list[RescueEvent]) -> list[RescueEvent]:
    """The respawn lines: where the server had the new player once every respawn handler had run."""
    return [event for event in events if event.action == "respawned"]


def judge_respawned_at(events: list[RescueEvent], spots: dict[str, tuple[float, float, float]], reach: float = 2.0) -> tuple[bool, str]:
    """Whether every respawn line has the player at one of the named spots, within reach on each axis, and at least one line exists."""
    lines = respawns(events)
    if not lines:
        return False, "no respawned line"
    for line in lines:
        near = [name for name, spot in spots.items() if all(abs(line.pos[i] - spot[i]) <= reach for i in range(3))]
        if not near:
            return False, f"the server had the player at {list(line.pos)} at tick {line.tick} (depth {line.depth}), not at {spots}"
    return True, "; ".join(f"{line.pos} at tick {line.tick}" for line in lines)


def judge_no_depth_after_respawn(events: list[RescueEvent]) -> tuple[bool, str]:
    """Whether no depth trigger follows a respawn line: a player who woke up where they should be is not in the crush zone."""
    seen = False
    for event in events:
        seen = seen or event.action == "respawned"
        if seen and event.trigger == "depth" and event.action in ("trigger", "observe_only", "teleport"):
            return False, f"{event.action} depth at tick {event.tick}, position {list(event.pos)}"
    return True, "no depth line after the respawn"


def cabin_spot(log: str) -> tuple[float, float, float] | None:
    """Where the mod's own log says it put the last player who respawned in the sea inside the launched sub."""
    hits = CABIN_SPOT.findall(log)
    return (float(hits[-1][0]), float(hits[-1][1]), float(hits[-1][2])) if hits else None


def dome_spot(log: str) -> tuple[float, float, float] | None:
    """Where the mod's own log says it sent the last player who respawned in the sea to a dome: the middle of that block."""
    hits = DOME_SPOT.findall(log)
    return (int(hits[-1][0]) + 0.5, float(hits[-1][1]), int(hits[-1][2]) + 0.5) if hits else None
