"""The standing crew: a player who stands and walks in the cabin of the launched sub while it cruises, turns, rises and dives.

A server run cannot hold a real player (NeoForge's FakePlayer is invulnerable and never ticks, and nothing moves
it the way a client's keys do), so this is a client check. The real client holds W and S, jumps, steps off the seat
and stands still on the invisible display, while the ship is flown by the voyage loop of the client tier. What the
player did is read from the server's own log: the mod's test-only `/packpack probe crew <ticks>` writes a PPCREW line
every few ticks with the player's position in the ship's plot (the frame that does not move with the ship), what
Deep Seas says about their eye, their air and their health. `judge` turns those lines into checks, with no game.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

import start_sub

Cell = tuple[int, int, int]

EVERY_TICKS = 2
# How high above the feet the middle of the body and the head are, which are the points that must be in the cabin's air.
BODY_MIDDLE = 0.9
HEAD_OFFSET = 1.62
# The first ticks after the launch belong to the launch checks (the cabin is scanned by Deep Seas then).
SETTLE_TICKS = 100
# A ship that comes back with its player is loaded again, and Deep Seas has not counted its cabin yet for the first ticks
# (LaunchGuard scans it at once, 2 to 4 ticks in the runs); those are left out of the run's checks and read by `relogs`.
RELOG_SETTLE_TICKS = 6
# How long after the return `relogs` watches for damage: Sable waits 160 ticks for a client to get the ship, plus a margin.
RELOG_WATCH_TICKS = 200
# The client of a returning player sends the position it was given at login once more, 46 to 48 ticks after the return
# in each run of two with CrewReturn, and for the one sample before the ship takes them back the player is at that world
# position: Sable's freeze and the client's, not a player left behind. It is told by its signature (within this many blocks
# of the first sample after the return, not tracked, right after a tracked sample more than a block from it), reported and
# never counted as a drift, and any other lapse still is one.
STALE_TOLERANCE = 0.3
# A silence in the samples this long is a player who was not in the game.
GAP_TICKS = 40
# A walk that carries the player less than this toward the end it heads for did not happen, so a pass would mean nothing,
# unless the player started it within END_REACH of that end (the walks follow each other, and a loaded machine lets one
# reach the end before the next begins) and did not go the other way.
MIN_WALK_BLOCKS = 1.5
END_REACH = 1.5
WRONG_WAY_BLOCKS = 0.3
# The bow is at the plot's high x.
KEY_TOWARD = {"w": 1, "s": -1}
LINE = re.compile(
    r"PPCREW tick=(?P<tick>\d+) player=(?P<player>\S+) pos=(?P<pos>\S+) plot=(?P<plot>\S+) tracking=(?P<tracking>true|false) "
    r"ship=(?P<ship>\S+) health=(?P<health>[\d.]+) air=(?P<air>-?\d+) onGround=(?P<ground>true|false) "
    r"inWater=(?P<water>true|false) eyeInWater=(?P<eye_water>true|false) sealedEye=(?P<sealed_eye>true|false) "
    r"sealedFeet=(?P<sealed_feet>true|false) vehicle=(?P<vehicle>\S+) motion=(?P<motion>\S+)")
DAMAGE = re.compile(r"PPCREW damage tick=(?P<tick>\d+) player=(?P<player>\S+) type=(?P<type>\S+) amount=(?P<amount>\S+) health=(?P<health>\S+)")


@dataclass(frozen=True)
class CrewSample:
    tick: int
    pos: tuple[float, float, float]
    plot: tuple[float, float, float] | None
    tracking: bool
    health: float
    air: int
    on_ground: bool
    in_water: bool
    eye_in_water: bool
    sealed_eye: bool
    sealed_feet: bool
    vehicle: str


def floats(text: str) -> tuple[float, ...]:
    return tuple(float(part) for part in text.split(","))


def parse_samples(log: str, player: str) -> tuple[list[CrewSample], list[dict]]:
    """The player's PPCREW samples and damage events in a slice of the server log, in the order they were logged."""
    samples: list[CrewSample] = []
    damage: list[dict] = []
    for line in log.splitlines():
        if (hit := DAMAGE.search(line)) and hit["player"] == player:
            damage.append({"tick": int(hit["tick"]), "type": hit["type"], "amount": hit["amount"], "health": hit["health"]})
        elif (hit := LINE.search(line)) and hit["player"] == player:
            samples.append(CrewSample(
                tick=int(hit["tick"]), pos=floats(hit["pos"]), plot=None if hit["plot"] == "none" else floats(hit["plot"]),
                tracking=hit["tracking"] == "true", health=float(hit["health"]), air=int(hit["air"]),
                on_ground=hit["ground"] == "true", in_water=hit["water"] == "true", eye_in_water=hit["eye_water"] == "true",
                sealed_eye=hit["sealed_eye"] == "true", sealed_feet=hit["sealed_feet"] == "true",
                vehicle=hit["vehicle"]))
    return samples, damage


def cabin_air() -> frozenset[Cell]:
    """The build cells of air inside the hull's skin: where a person can be and be counted as inside."""
    return frozenset(start_sub.hull_cells()[1])


def cell_of(plot: tuple[float, float, float], offset: Cell, rise: float = 0.0) -> Cell:
    return tuple(math.floor(plot[i] - offset[i] + (rise if i == 1 else 0.0)) for i in range(3))


def in_cabin(sample: CrewSample, offset: Cell, air: frozenset[Cell]) -> bool:
    """Whether the middle of the player's body and their head are in the cabin's air, in the ship's own frame.

    The feet are not asked: a player on the seat sits 0.2 below the deck's top, which is inside the deck's cell."""
    if sample.plot is None:
        return False
    return cell_of(sample.plot, offset, BODY_MIDDLE) in air and cell_of(sample.plot, offset, HEAD_OFFSET - 0.05) in air


def distance_outside(sample: CrewSample, offset: Cell, air: frozenset[Cell]) -> float:
    """How far, in blocks, the player's feet are from the nearest cabin air cell; 0 when they are in the cabin."""
    if sample.plot is None:
        return float("inf")
    x, y, z = (sample.plot[i] - offset[i] for i in range(3))
    return min((max(abs(x - (c[0] + 0.5)) - 0.5, 0) ** 2 + max(abs(y - (c[1] + 0.5)) - 0.5, 0) ** 2
                + max(abs(z - (c[2] + 0.5)) - 0.5, 0) ** 2) ** 0.5 for c in air)


@dataclass(frozen=True)
class Phase:
    """What the crew member and the helm are doing from `start` to `end` seconds after the voyage began."""

    start: float
    end: float
    label: str
    key: str | None = None
    lever: str | None = None
    jump: bool = False
    dismount: bool = False
    relog: bool = False
    walk_axis: int | None = None
    place: Cell | None = None

    @property
    def toward(self) -> int | None:
        """+1 for a walk toward the bow, -1 toward the stern, None for a phase that is not a walk."""
        return KEY_TOWARD.get(self.key or "") if self.walk_axis is not None else None


@dataclass(frozen=True)
class Walk:
    """The ticks a walk spanned and the end of the cabin it heads for (+1 the bow, -1 the stern)."""

    start: int
    end: int
    toward: int
    # The player was put on the deck at its start, so what they walked is the teleport's and only how far they got counts.
    placed: bool = False


# Where the chin run starts: the deck cell two blocks off the middle line and a few blocks aft of the glass step, clear of
# the onboard computer.
CHIN_STEP: Cell = (9, start_sub.BRIDGE_Y, 1)

# The seconds are after the voyage began (AHEAD latched, FOLLOW and GOVERNOR on), the ship still seated at the start.
SCHEDULE = (
    Phase(6.0, 7.0, "step off the seat while she moves", dismount=True),
    Phase(12.0, 20.0, "stand still"),
    Phase(20.0, 26.0, "walk fore", key="w", walk_axis=0),
    Phase(26.0, 32.0, "walk aft", key="s", walk_axis=0),
    Phase(32.0, 36.0, "jump in place", jump=True),
    Phase(40.0, 48.0, "walk fore through a turn to port", key="w", lever="PORT", walk_axis=0),
    Phase(50.0, 58.0, "walk aft through a turn to starboard", key="s", lever="STBD", walk_axis=0),
    Phase(60.0, 66.0, "walk fore and jump while she rises", key="w", lever="RISE", jump=True, walk_axis=0),
    Phase(68.0, 74.0, "walk aft while she dives", key="s", lever="DIVE", walk_axis=0),
    Phase(74.0, 82.0, "walk aft to the stern", key="s", walk_axis=0),
    Phase(82.0, 90.0, "stand still at the stern"),
    Phase(92.0, 93.0, "log out and back in while she moves", relog=True),
    # After the relog (about 11 s of the voyage's clock) and its watch (10 s more). The step the hull's glass makes at the
    # bow, two blocks off the middle line, had a recess one block high above it, and a player who jumped onto the step had
    # their head in the glass for as long as they stayed (docs/testing.md, "The standing crew"). The walks of the voyage
    # take that line on some runs and not on others, so this one is put there.
    Phase(118.0, 126.0, "run and jump at the bow's chin", key="w", jump=True, walk_axis=0, place=CHIN_STEP),
)
JUMP_EVERY_S = 0.8


@dataclass
class Choreography:
    """The crew's schedule against the voyage's clock: which key is held, which lever is forced, and when to jump."""

    phases: tuple[Phase, ...] = SCHEDULE
    last_jump: float = -10.0
    done_dismount: bool = False
    done_relog: bool = False
    placed: set[str] = field(default_factory=set)
    stamps: list[tuple[str, int]] = field(default_factory=list)

    @property
    def length(self) -> float:
        return max(p.end for p in self.phases)

    def active(self, seconds: float) -> list[Phase]:
        return [p for p in self.phases if p.start <= seconds < p.end]

    def wanted_keys(self, seconds: float) -> set[str]:
        return {p.key for p in self.active(seconds) if p.key}

    def forced_levers(self, seconds: float) -> dict[str, bool]:
        return {p.lever: True for p in self.active(seconds) if p.lever}

    def jump_now(self, seconds: float) -> bool:
        if any(p.jump for p in self.active(seconds)) and seconds - self.last_jump >= JUMP_EVERY_S:
            self.last_jump = seconds
            return True
        return False

    def dismount_now(self, seconds: float) -> bool:
        if not self.done_dismount and any(p.dismount for p in self.active(seconds)):
            self.done_dismount = True
            return True
        return False

    def place_now(self, seconds: float) -> Cell | None:
        """The deck cell a phase that has just begun puts the player on, once."""
        for phase in self.active(seconds):
            if phase.place is not None and phase.label not in self.placed:
                self.placed.add(phase.label)
                return phase.place
        return None

    def relog_now(self, seconds: float) -> bool:
        if not self.done_relog and any(p.relog for p in self.active(seconds)):
            self.done_relog = True
            return True
        return False

    def walks(self, ticks_by_seconds: dict[float, int]) -> dict[str, Walk]:
        """Every walk of the schedule, with the ticks it spanned and the end it heads for."""
        found: dict[str, Walk] = {}
        for phase in self.phases:
            window = self.window(phase.label, ticks_by_seconds)
            if phase.toward is not None and window:
                found[phase.label] = Walk(window[0], window[1], phase.toward, placed=phase.place is not None)
        return found

    def window(self, label: str, ticks_by_seconds: dict[float, int]) -> tuple[int, int] | None:
        """The ticks a phase spanned, given the server tick that was read at some seconds into the voyage."""
        phase = next((p for p in self.phases if p.label == label), None)
        if phase is None or not ticks_by_seconds:
            return None
        start = _tick_at(phase.start, ticks_by_seconds)
        end = _tick_at(phase.end, ticks_by_seconds)
        return start, end


def _tick_at(seconds: float, ticks_by_seconds: dict[float, int]) -> int:
    nearest = min(ticks_by_seconds, key=lambda s: abs(s - seconds))
    return ticks_by_seconds[nearest] + round((seconds - nearest) * 20)


@dataclass
class Relog:
    """What happened to a player who came back aboard a ship that was moving, from the tick they were back."""

    tick: int
    in_cabin: bool
    sealed_after: int | None
    drifted: list[int]
    untracked: list[int]
    untracked_run: int
    stale_position: list[int]
    hurt: list[dict]
    lowest_health: float


@dataclass
class Verdict:
    samples: int
    outside: list[tuple[int, float]]
    hurt: list[dict]
    wet: list[int]
    unsealed: list[int]
    stepped_off: bool
    walked: dict[str, float]
    began_at_the_end: dict[str, bool]
    went_the_wrong_way: dict[str, bool]
    reached_the_end: dict[str, bool]
    lowest_health: float
    lowest_air: int
    min_deck: float
    not_tracking: list[int]
    relogs: list[Relog]


def login_position_again(samples: list[CrewSample], arrival: int) -> set[int]:
    """The ticks, after the settling, at which a player the ship had been carrying is back at exactly the world position
    they logged in at, untracked, after a sample that was away from it."""
    after = [s for s in samples if s.tick >= arrival]
    if not after:
        return set()
    login = after[0].pos

    def at_login(s: CrewSample) -> bool:
        return all(abs(s.pos[i] - login[i]) <= STALE_TOLERANCE for i in range(3))

    def away(s: CrewSample) -> bool:
        return any(abs(s.pos[i] - login[i]) > 1.0 for i in range(3))

    return {now.tick for before, now in zip(after, after[1:], strict=False)
            if now.tick >= arrival + RELOG_SETTLE_TICKS and not now.tracking and at_login(now)
            and before.tracking and away(before)}


def returns(samples: list[CrewSample]) -> list[int]:
    """The ticks a player came back in: the first sample after a silence in the log."""
    return [now.tick for before, now in zip(samples, samples[1:], strict=False) if now.tick - before.tick > GAP_TICKS]


def longest_run(flags: list[bool]) -> int:
    best = run = 0
    for flag in flags:
        run = run + 1 if flag else 0
        best = max(best, run)
    return best


def judge(samples: list[CrewSample], damage: list[dict], offset: Cell, launch_tick: int, windows: dict[str, Walk],
          air: frozenset[Cell] | None = None) -> Verdict:
    """What the crew member's samples say: pure, so it is tested with samples made up by hand."""
    air = cabin_air() if air is None else air
    back = returns(samples)
    stale = set().union(*(login_position_again(samples, arrival) for arrival in back))

    def coming_back(tick: int) -> bool:
        return any(arrival <= tick < arrival + RELOG_SETTLE_TICKS for arrival in back)

    settled = [s for s in samples if s.tick >= launch_tick + SETTLE_TICKS and not coming_back(s.tick) and s.tick not in stale]
    outside = [(s.tick, round(distance_outside(s, offset, air), 2)) for s in settled if not in_cabin(s, offset, air)]
    wet = [s.tick for s in settled if s.in_water or s.eye_in_water]
    unsealed = [s.tick for s in settled if not s.sealed_eye]
    walked: dict[str, float] = {}
    began_at_the_end: dict[str, bool] = {}
    went_the_wrong_way: dict[str, bool] = {}
    reached_the_end: dict[str, bool] = {}
    cabin_x = [c[0] for c in air]
    for label, walk in windows.items():
        inside = [s for s in settled if walk.start <= s.tick < walk.end and s.plot is not None]
        if len(inside) >= 2:
            first = inside[0].plot[0]
            end_x = max(cabin_x) + 1 if walk.toward > 0 else min(cabin_x)
            if walk.placed:
                furthest = max((s.plot[0] - offset[0]) * walk.toward for s in inside) * walk.toward
                reached_the_end[label] = abs(end_x - furthest) <= END_REACH
                continue
            progress = [(s.plot[0] - first) * walk.toward for s in inside]
            walked[label] = round(max(progress), 2)
            went_the_wrong_way[label] = min(progress) < -WRONG_WAY_BLOCKS
            began_at_the_end[label] = abs(end_x - (first - offset[0])) <= END_REACH
    plot_y = [s.plot[1] - offset[1] for s in settled if s.plot is not None and s.vehicle == "none"]
    stepped = bool(settled) and any(s.vehicle != "none" for s in samples) and any(
        s.vehicle == "none" and (not back or s.tick < back[0]) for s in settled)
    relogs = []
    for arrival in back:
        after = [s for s in samples if arrival <= s.tick < arrival + RELOG_WATCH_TICKS]
        sealed = next((s.tick - arrival for s in after if s.sealed_eye), None)
        located = next((s for s in after if s.plot is not None), None)
        stale_ticks = login_position_again(samples, arrival)
        counted = [s for s in after if s.tick >= arrival + RELOG_SETTLE_TICKS and s.tick not in stale_ticks]
        relogs.append(Relog(arrival, located is not None and in_cabin(located, offset, air), sealed,
                            [s.tick for s in after if s.tick >= arrival + RELOG_SETTLE_TICKS and not in_cabin(s, offset, air)
                             and s.tick not in stale_ticks],
                            [s.tick for s in counted if not s.tracking],
                            longest_run([not s.tracking for s in counted]),
                            sorted(stale_ticks & {s.tick for s in after}),
                            [d for d in damage if arrival <= d["tick"] < arrival + RELOG_WATCH_TICKS],
                            min(s.health for s in after)))
    return Verdict(
        samples=len(settled), outside=outside, hurt=[d for d in damage if d["tick"] >= launch_tick + SETTLE_TICKS],
        wet=wet, unsealed=unsealed, stepped_off=stepped, walked=walked, began_at_the_end=began_at_the_end,
        went_the_wrong_way=went_the_wrong_way, reached_the_end=reached_the_end,
        lowest_health=min((s.health for s in settled), default=0.0), lowest_air=min((s.air for s in settled), default=0),
        min_deck=round(min(plot_y, default=0.0), 2), not_tracking=[s.tick for s in settled if not s.tracking], relogs=relogs)


def tracked_after_return(verdict: Verdict) -> bool:
    """Whether the one return the choreography makes had the ship tracking the player at every sample once it settled."""
    return len(verdict.relogs) == 1 and all(not r.untracked for r in verdict.relogs)


def say(verdict: Verdict) -> str:
    return (f"{verdict.samples} samples, lowest health {verdict.lowest_health:g}, lowest air {verdict.lowest_air}, "
            f"feet no lower than y {verdict.min_deck} (deck {start_sub.STAND_Y}), "
            f"{len(verdict.outside)} outside the cabin" + (f" (first {verdict.outside[0]})" if verdict.outside else "")
            + f", {len(verdict.wet)} wet, {len(verdict.unsealed)} unsealed, {len(verdict.hurt)} hurt"
            + "".join(f"; back aboard at {r.tick}: sealed after {r.sealed_after} ticks, {len(r.drifted)} ticks outside the cabin, "
                      f"{len(r.untracked)} samples not tracked by the ship, {len(r.stale_position)} at the login position again, lowest health {r.lowest_health:g}, "
                      f"{len(r.hurt)} hurt" for r in verdict.relogs))


def walks_happened(verdict: Verdict) -> bool:
    """Whether the player walked: some walk carried them toward its end, and each did, or began at that end and never went
    the other way; and a run they were put on the deck for got to the end it heads for."""
    def counts(label: str, progress: float) -> bool:
        return progress >= MIN_WALK_BLOCKS or (
            verdict.began_at_the_end.get(label, False) and not verdict.went_the_wrong_way.get(label, False))

    return any(w >= MIN_WALK_BLOCKS for w in verdict.walked.values()) and all(
        counts(label, w) for label, w in verdict.walked.items()) and all(verdict.reached_the_end.values())
