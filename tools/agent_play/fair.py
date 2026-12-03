"""Fair mode: what the agent may see, what it may name, and how a breach is noticed.

The server blocks the commands (the tweaks mod's `/packpack agent fair on`); this module is the Python half: the
allow-list of observation fields, the filter that applies it, the registry of places the agent has discovered, and the
reader of the `PPFAIR` lines the server logs for every command a tagged player tried.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field

FAIR = "fair"
GOD = "god"
MODES = (FAIR, GOD)
PLAYER_VISIBLE = "player_visible"
HARNESS_ONLY = "harness_only"
PPFAIR_LINE = re.compile(r"PPFAIR (?P<json>\{.*\})\s*$")


@dataclass(frozen=True)
class FairField:
    """One field `observe` can return, and where a player sees it."""

    visibility: str
    where: str
    visible_if: Callable[[dict], bool] | None = field(default=None, compare=False)


def _air_bar_renders(obs: dict) -> bool:
    return bool(obs.get("in_water")) or obs.get("air", 0) < obs.get("max_air", 300)


FAIR_INFO: dict[str, FairField] = {
    "pos": FairField(PLAYER_VISIBLE, "the F3 screen shows coordinates"),
    "yaw": FairField(PLAYER_VISIBLE, "the F3 screen shows the facing"),
    "pitch": FairField(PLAYER_VISIBLE, "the F3 screen shows the facing"),
    "health": FairField(PLAYER_VISIBLE, "the heart bar"),
    "food": FairField(PLAYER_VISIBLE, "the hunger bar"),
    "air": FairField(PLAYER_VISIBLE, "the air bar, drawn only while it is not full or the head is in water", _air_bar_renders),
    "max_air": FairField(PLAYER_VISIBLE, "the air bar, drawn only while it is not full or the head is in water", _air_bar_renders),
    "in_water": FairField(PLAYER_VISIBLE, "the swimming pose and the water overlay"),
    "on_ground": FairField(PLAYER_VISIBLE, "whether the player stands, falls or swims"),
    "held": FairField(PLAYER_VISIBLE, "the item in the hand"),
    "hotbar": FairField(PLAYER_VISIBLE, "the hotbar"),
    "equipment": FairField(PLAYER_VISIBLE, "the armour on the player and in the inventory screen"),
    "screen_kind": FairField(PLAYER_VISIBLE, "the open screen"),
    "screen_title": FairField(PLAYER_VISIBLE, "the open screen's title"),
    "crosshair": FairField(PLAYER_VISIBLE, "what the crosshair is on"),
    "chat": FairField(PLAYER_VISIBLE, "the chat window"),
    "milestones": FairField(PLAYER_VISIBLE, "the quest toasts"),
    "warnings": FairField(PLAYER_VISIBLE, "action bar messages"),
    "effects": FairField(PLAYER_VISIBLE, "the status effect icons"),
    "depth_m": FairField(HARNESS_ONLY, "only a depth gauge item would tell a player"),
    "sealed": FairField(HARNESS_ONLY, "Deep Seas' sealed-at-eye flag is never shown"),
    "frame": FairField(HARNESS_ONLY, "whether the player stands on a Sable ship"),
    "ship": FairField(HARNESS_ONLY, "the ship's pose and id"),
    "feet_cell": FairField(HARNESS_ONLY, "the integer cell in the ship's own frame"),
    "last_rescue": FairField(HARNESS_ONLY, "the watchdog's record"),
    "rescues": FairField(HARNESS_ONLY, "the watchdog's count"),
    "dimension": FairField(PLAYER_VISIBLE, "the F3 screen"),
}
OBSERVE_FIELDS = frozenset(FAIR_INFO)


def filter_observation(obs: dict, mode: str) -> dict:
    """The observation as a player of this mode would have it: fair keeps only what the table says a player sees."""
    if mode == GOD:
        return dict(obs)
    kept = {}
    for name, value in obs.items():
        info = FAIR_INFO.get(name)
        if info is None or info.visibility != PLAYER_VISIBLE:
            continue
        if info.visible_if is not None and not info.visible_if(obs):
            continue
        kept[name] = value
    return kept


def untagged_fields(obs: dict) -> list[str]:
    """Fields an observation carries that the allow-list does not name; a test makes this list empty."""
    return sorted(set(obs) - OBSERVE_FIELDS)


class FairError(RuntimeError):
    def __init__(self, code: str, message: str, hint: str = "") -> None:
        super().__init__(message)
        self.code, self.message, self.hint = code, message, hint


def check_chat(text: str, mode: str) -> str:
    """The text a plain chat may carry. A leading slash is refused early here, and again by the server."""
    stripped = text.strip()
    if not stripped:
        raise FairError("empty_chat", "nothing to say")
    if stripped.startswith("/") and mode == FAIR:
        raise FairError("command_refused", "chat is plain text in fair mode; a leading / is refused",
                        "the server logs it as a fair breach")
    return stripped


class DiscoveredPoints:
    """The cells the agent has seen for itself: its own positions and what its crosshair has been on.

    `goto` in fair mode takes only coordinates from here or within `NEAR` blocks of one, so a number the agent was
    never shown (a dome, a sub's helm) cannot be typed in."""

    NEAR = 12.0

    def __init__(self) -> None:
        self.points: list[tuple[float, float, float]] = []

    def add(self, point: tuple[float, float, float]) -> None:
        rounded = (round(point[0]), round(point[1]), round(point[2]))
        if rounded not in self.points:
            self.points.append(rounded)

    def knows(self, target: tuple[float, float, float]) -> bool:
        return any(sum((a - b) ** 2 for a, b in zip(point, target, strict=True)) ** 0.5 <= self.NEAR for point in self.points)


def resolve_target(target, mode: str, discovered: DiscoveredPoints,
                   names: dict[str, tuple[float, float, float]] | None = None) -> tuple[float, float, float]:
    """Coordinates for `goto`. Named places exist only in god mode; fair mode takes numbers it has seen."""
    if isinstance(target, str):
        if mode == FAIR:
            raise FairError("named_target_refused", f"{target!r} is a name; fair mode takes coordinates",
                            "look around and give x, y, z")
        if target not in (names or {}):
            raise FairError("named_target_unknown", f"{target!r} is not one of {sorted(names or {})}")
        return tuple((names or {})[target])
    if len(target) != 3:
        raise FairError("bad_target", "a target is x, y, z")
    missing = [axis for axis, v in zip("xyz", target, strict=True) if v is None]
    if missing:
        raise FairError("bad_target", f"a target is x, y and z, and {' and '.join(missing)} is missing",
                        "observe gives your own position; use its y for a spot on the same level")
    point = tuple(float(v) for v in target)
    if mode == FAIR and not discovered.knows(point):
        raise FairError("unseen_target", "that spot is not near anywhere you have been or looked at",
                        "walk or look toward it first, then give coordinates near what you saw")
    return point


@dataclass(frozen=True)
class FairBreach:
    tick: int
    player: str
    command: str


def parse_breaches(log: str) -> list[FairBreach]:
    """Every PPFAIR line of a slice of the server log, in order."""
    found = []
    for line in log.splitlines():
        hit = PPFAIR_LINE.search(line)
        if hit:
            raw = json.loads(hit["json"])
            found.append(FairBreach(int(raw["tick"]), raw["player"], raw["command"]))
    return found


class FairWatch:
    """Reads the server log from a mark and reports each breach once; a negative control says which it expects."""

    def __init__(self, read_since: Callable[[int], str], mark: Callable[[], int]) -> None:
        self._read_since = read_since
        self._mark = mark
        self._offset = mark()
        self._seen = 0
        self._expected: list[str] = []

    def expect(self, command: str) -> None:
        self._expected.append(command)

    def poll(self) -> list[tuple[FairBreach, bool]]:
        """New breaches since the last poll, each with whether a test announced it."""
        breaches = parse_breaches(self._read_since(self._offset))
        fresh, self._seen = breaches[self._seen:], len(breaches)
        out = []
        for breach in fresh:
            expected = breach.command in self._expected
            if expected:
                self._expected.remove(breach.command)
            out.append((breach, expected))
        return out
