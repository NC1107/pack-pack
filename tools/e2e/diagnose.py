"""Why did the ship not do what was asked? The diagnosis cascade over a run's telemetry samples.

Samples are packpack-ship/1 lines (tests/e2e/fixtures/ship_v1.schema.json) as the mod prints them, plus the
blocks the harness adds (run_id, boot_id, command, clock, kinetics, hull, crew and the oracle's).

No moving-ship result may blame a mod until terrain contact has been ruled out by two independent
sources: the mod's own clearance and contacts, and the oracle's clearance from the region files (each
sample's `oracle` block, added by oracle.annotate). The steps run in order and the first match wins:

 1 RUN_INVALID, 2 UNLOADED, 3 CLOCK, 4 SENSING_MISMATCH, 5 TERRAIN_CONTACT, 6 TERRAIN_GOVERNED,
 7 PROPULSION, 8 DEPTH, 9 SEAL_CREW, 10 MASS, 11 UNKNOWN.

One exception to the order: a contact in the mod's contact log, or a hull cell the oracle's 3D check finds against
a hard block, is the hull touching something, which no sensing disagreement can explain away, so it is
TERRAIN_CONTACT even when the two clearances disagree.

A cause after step 6 only stands when terrain_status is "clear": both sources present, agreeing, and
showing no contact. Otherwise it becomes TERRAIN_UNRESOLVED and says what it was rewritten from.
"""

from __future__ import annotations

from bisect import bisect_right
from collections.abc import Callable
from dataclasses import dataclass, field

TICKS_PER_SECOND = 20
RUN_INVALID = "RUN_INVALID"
UNLOADED = "UNLOADED"
CLOCK = "CLOCK"
SENSING_MISMATCH = "SENSING_MISMATCH"
TERRAIN_CONTACT = "TERRAIN_CONTACT"
TERRAIN_GOVERNED = "TERRAIN_GOVERNED"
PROPULSION = "PROPULSION"
DEPTH = "DEPTH"
SEAL_CREW = "SEAL_CREW"
MASS = "MASS"
UNKNOWN = "UNKNOWN"
TERRAIN_UNRESOLVED = "TERRAIN_UNRESOLVED"
HEALTHY = "NONE"
CAUSES = (RUN_INVALID, UNLOADED, CLOCK, SENSING_MISMATCH, TERRAIN_CONTACT, TERRAIN_GOVERNED, PROPULSION, DEPTH,
          SEAL_CREW, MASS, UNKNOWN)
AFTER_TERRAIN = (PROPULSION, DEPTH, SEAL_CREW, MASS, UNKNOWN)
REQUIRED = ("schema", "run_id", "boot_id", "tick", "uuid", "loaded")
REQUIRED_LOADED = ("pos", "hspeed")
SCHEMA = "packpack-ship/1"
COMPUTER = "create_submarine:command_sub"
DUMP_SAMPLES = 30
# The governor's drive states: LIMIT turns the screw down a step through the shaft seal, BRAKE cuts it at the gearshift.
GOVERNED_STATES = ("LIMIT", "BRAKE")
# A drive that was governed a moment ago still reads as stopped or slow at the next sample: the screw spins up over
# about a second after a release, so a sample taken right after one is not a fault of the drive.
GOVERNED_AFTERGLOW_TICKS = 40


@dataclass
class Settings:
    boot_id: str | None = None
    # Boots of the same run before boot_id: a restart gives the server a new boot, and the run is still one run.
    earlier_boots: tuple[str, ...] = ()
    expect_frozen: bool = False
    stall_seconds: float = 5.0
    stall_floor_mps: float = 0.3
    stall_fraction: float = 0.25
    contact_clearance: float = 0.5
    # Both sources count a floor from the same whole block's top face and share the hull's underside, so honest
    # readings differ by pose rounding alone: 0.0015 at most over every sample of sub.controls, sub.reload,
    # sub.kinetics and ch1.voyage_straight once the two collision rules matched. A different floor block is a block.
    mismatch_blocks: float = 0.1
    sense_range: float = 24.0
    depth_error: float = 2.0
    depth_seconds: float = 60.0
    mass_drift: float = 0.05
    hermetic_grace_s: float = 10.0
    expected_hspeed: float | None = None
    # Under LIMIT the screw turns at Limit times the thruster's speed. Neighbouring steps are a factor of two apart, so
    # a screw 40 percent off the share is a step off or stopped, and the shaft's own rounding is far inside it.
    limit_tolerance: float = 0.4


@dataclass
class Diagnosis:
    cause: str
    terrain_status: str
    evidence: list[str] = field(default_factory=list)
    stall: tuple[int, int] | None = None
    rewritten_from: str | None = None
    dump: list[dict] = field(default_factory=list)
    track: list[dict] = field(default_factory=list)

    @property
    def terrain_line(self) -> str:
        if self.terrain_status == "clear":
            return "terrain_contact=none (mod + oracle)"
        return f"terrain_contact={self.terrain_status}"

    def report(self) -> str:
        head = f"diagnosis {self.cause}" + (f" (was {self.rewritten_from})" if self.rewritten_from else "")
        return "\n".join([head, *(f"  {line}" for line in self.evidence), f"  {self.terrain_line}"])


def seconds(ticks: int) -> float:
    return ticks / TICKS_PER_SECOND


def dig(sample: dict, *path, default=None):
    node = sample
    for key in path:
        if not isinstance(node, dict) or node.get(key) is None:
            return default
        node = node[key]
    return node


def computer(sample: dict) -> dict | None:
    """The onboard computer's NBT subset, from the mod's block entity list."""
    entries = dig(sample, "blocks", COMPUTER)
    return entries[0].get("nbt") if entries else None


def governor(sample: dict) -> dict:
    return dig(sample, "helm", "nbt", "Governor", default={})


def governed_at(samples: list[dict]) -> Callable[[int], bool]:
    """Whether the governor was limiting or braking the drive at a tick, or within the afterglow before it."""
    ticks = sorted(s["tick"] for s in samples if governor(s).get("State") in GOVERNED_STATES)

    def governed(tick: int) -> bool:
        at = bisect_right(ticks, tick)
        return at > 0 and tick - ticks[at - 1] <= GOVERNED_AFTERGLOW_TICKS

    return governed


def braked_at(samples: list[dict]) -> Callable[[int], bool]:
    """Whether the governor was braking at a tick, or within the afterglow after it: the only time a screw at rest is the
    governor's doing. Under LIMIT the screw turns at the step's share, so a stopped one is a fault of the drive."""
    ticks = sorted(s["tick"] for s in samples if governor(s).get("State") == "BRAKE")

    def braked(tick: int) -> bool:
        at = bisect_right(ticks, tick)
        return at > 0 and tick - ticks[at - 1] <= GOVERNED_AFTERGLOW_TICKS

    return braked


def limit_changed_at(samples: list[dict]) -> Callable[[int], bool]:
    """Whether the governor's step changed at a tick or within the afterglow before it, while the screw follows."""
    ticks = []
    previous = None
    for s in samples:
        limit = governor(s).get("Limit")
        if previous is not None and limit != previous:
            ticks.append(s["tick"])
        previous = limit

    def changed(tick: int) -> bool:
        at = bisect_right(ticks, tick)
        return at > 0 and tick - ticks[at - 1] <= GOVERNED_AFTERGLOW_TICKS

    return changed


def limited_screw_faults(samples: list[dict], settings: Settings) -> list[dict]:
    """Samples under LIMIT whose screw is far from Limit times the thruster, a stopped one included, once a release
    from BRAKE or a change of step has had its afterglow."""
    braked = braked_at(samples)
    changed = limit_changed_at(samples)
    faults = []
    for s in samples:
        state = governor(s)
        drive = s.get("kinetics") or {}
        if state.get("State") != "LIMIT" or not commanded(s) or state.get("Limit") is None:
            continue
        if drive.get("screw_speed") is None or not drive.get("thruster_speed"):
            continue
        if braked(s["tick"]) or changed(s["tick"]):
            continue
        share = state["Limit"] * abs(drive["thruster_speed"])
        if abs(abs(drive["screw_speed"]) - share) > settings.limit_tolerance * share:
            faults.append(s)
    return faults


def contact_count(samples: list[dict]) -> int:
    return max((dig(s, "contacts", "count", default=0) for s in samples), default=0)


def touching(samples: list[dict]) -> list[dict]:
    """Samples in which the oracle's 3D check found a hull cell touching a hard world block."""
    return [s for s in samples if dig(s, "oracle", "touch", "cells", default=0) > 0]


def touch_line(sample: dict, count: int) -> str:
    """What the oracle's 3D check saw: which hull cell touched which world cell, from the first sample that had it."""
    first = sample["oracle"]["touch"].get("first") or {}
    pair = f", hull cell {first['cell']} against world cell {first['world']}" if first else ""
    return f"oracle 3D check: {sample['oracle']['touch']['cells']} hull cell(s) touch the world at tick {sample['tick']}{pair} ({count} sample(s))"


def commanded(sample: dict) -> bool:
    return bool(dig(sample, "command", "ahead") or dig(sample, "command", "astern"))


def expected_speed(sample: dict, settings: Settings) -> float:
    return settings.expected_hspeed or dig(sample, "command", "expected_hspeed", default=0.0)


def below_expected(sample: dict, settings: Settings) -> bool:
    return sample["hspeed"] < max(settings.stall_floor_mps, settings.stall_fraction * expected_speed(sample, settings))


def sustained(samples: list[dict], predicate: Callable[[dict], bool], duration_s: float) -> tuple[int, int] | None:
    """The first run of consecutive samples satisfying predicate that spans at least duration_s."""
    start = None
    for sample in samples:
        if predicate(sample):
            start = sample["tick"] if start is None else start
            if seconds(sample["tick"] - start) >= duration_s:
                return start, sample["tick"]
        else:
            start = None
    return None


def find_stall(samples: list[dict], settings: Settings) -> tuple[int, int] | None:
    return sustained(samples, lambda s: commanded(s) and below_expected(s, settings), settings.stall_seconds)


def terrain_status(samples: list[dict], settings: Settings) -> tuple[str, list[str]]:
    """clear when two sources agree there was no contact, contact when either saw one, else unresolved."""
    samples = [s for s in samples if s.get("loaded", True)]
    mod = [s["clearance_below"] for s in samples if s.get("clearance_below") is not None]
    oracle = [dig(s, "oracle", "clearance") for s in samples if dig(s, "oracle", "known")]
    contacts = contact_count(samples)
    evidence = []
    if contacts > 0:
        evidence.append(f"mod contact log: {contacts} contact(s)")
    if mod and min(mod) < settings.contact_clearance:
        evidence.append(f"mod clearance fell to {min(mod):.2f}")
    if oracle and min(oracle) < settings.contact_clearance:
        evidence.append(f"oracle clearance fell to {min(oracle):.2f}")
    touched = touching(samples)
    if touched:
        evidence.append(touch_line(touched[0], len(touched)))
    swept = [s for s in samples if (gap := dig(s, "oracle", "swept_clearance")) is not None
             and gap < settings.contact_clearance]
    if swept:
        evidence.append(f"the hull's path from the sample before meets the floor by tick {swept[0]['tick']} "
                        f"(swept clearance {swept[0]['oracle']['swept_clearance']:.2f})")
    if evidence:
        return "contact", evidence
    both = len(mod) == len(samples) and len(oracle) == len(samples) and bool(samples)
    return ("clear", []) if both else ("unresolved", ["a clearance source is missing for some samples"])


def mismatches(samples: list[dict], settings: Settings) -> list[tuple[dict, float, float]]:
    found = []
    for s in samples:
        mod, oracle = s.get("clearance_below"), dig(s, "oracle", "clearance")
        if mod is None or oracle is None or min(mod, oracle) > settings.sense_range:
            continue
        low, high = dig(s, "oracle", "clearance_range") or (oracle, oracle)
        if mod < low - settings.mismatch_blocks or mod > high + settings.mismatch_blocks:
            found.append((s, mod, oracle))
    return found


def check_invalid(samples: list[dict], settings: Settings) -> list[str]:
    if not samples:
        return ["no telemetry samples"]
    missing = sorted({key for s in samples for key in REQUIRED if key not in s}
                     | {key for s in samples if s.get("loaded") for key in REQUIRED_LOADED if key not in s})
    if missing:
        return [f"samples lack required fields: {', '.join(missing)}"]
    wrong = sorted({s["schema"] for s in samples if s["schema"] != SCHEMA})
    if wrong:
        return [f"unknown telemetry schema {wrong}"]
    if settings.boot_id is not None:
        mine = {settings.boot_id, *settings.earlier_boots}
        other = sorted({s["boot_id"] for s in samples if s["boot_id"] not in mine})
        if other:
            return [f"samples are from boot {other}, this run booted {settings.boot_id}"]
    return []


def check_unloaded(samples: list[dict], settings: Settings) -> list[str]:
    for s in samples:
        if not s["loaded"]:
            return [f"tick {s['tick']}: the ship is not loaded"]
        if s.get("unloaded_ahead"):
            return [f"tick {s['tick']}: chunks ahead of the ship are not loaded"]
    return []


def check_clock(samples: list[dict], settings: Settings) -> list[str]:
    for s in samples:
        clock = s.get("clock") or {}
        if clock.get("frozen") and not settings.expect_frozen:
            return [f"tick {s['tick']}: the game is frozen outside the harness's clock"]
    return []


def check_mismatch(samples: list[dict], settings: Settings) -> list[str]:
    found = mismatches(samples, settings)
    if not found:
        return []
    sample, mod, oracle = found[0]
    low, high = dig(sample, "oracle", "clearance_range") or (oracle, oracle)
    return [f"tick {sample['tick']}: mod clearance {mod:.2f}, oracle clearance {oracle:.2f} "
            f"(within the telemetry's rounding {low:.2f} to {high:.2f}), "
            f"{len(found)} sample(s) differ by more than {settings.mismatch_blocks:g}"]


def check_contact(samples: list[dict], settings: Settings) -> list[str]:
    """Direct evidence from either source: the mod's contact log saw the hull hit something, or the oracle's 3D check
    found a hull cell against a hard block."""
    found = []
    contacts = contact_count(samples)
    if contacts:
        last = next((s["contacts"]["last"] for s in reversed(samples) if dig(s, "contacts", "last")), [])
        block = f" ({last[-1]['block']})" if last and last[-1].get("block") else ""
        where = f", the last at tick {last[-1]['tick']} at {last[-1].get('pos')}{block}" if last else ""
        found.append(f"mod contact log: {contacts} contact(s){where}")
    if touched := touching(samples):
        found.append(touch_line(touched[0], len(touched)))
    return found


def check_governed(samples: list[dict], stall: tuple[int, int] | None, settings: Settings) -> list[str]:
    if not stall:
        return []
    governed = governed_at(samples)
    if not governed(stall[1]) or limited_screw_faults(samples, settings):
        return []
    window = [s for s in samples if stall[0] <= s["tick"] <= stall[1] and governed(s["tick"])]
    first = window[0]
    state = governor(first)
    if state.get("State") not in GOVERNED_STATES:
        before = [s for s in samples if s["tick"] < first["tick"] and governor(s).get("State") in GOVERNED_STATES]
        state = governor(before[-1])
    obstacle = state.get("Obstacle")
    where = f" at ({obstacle[0]}, {obstacle[1]}, {obstacle[2]})" if obstacle else ""
    how = "braked" if state.get("State") == "BRAKE" else f"limited the drive to {state.get('Limit', '?')}"
    return [f"the terrain governor {how} from tick {first['tick']} ({state.get('Reason')}){where}; "
            f"the stall runs from tick {stall[0]} to {stall[1]}"]


def check_propulsion(samples: list[dict], settings: Settings) -> list[str]:
    weak = [s for s in samples if commanded(s) and below_expected(s, settings)]
    braked = braked_at(samples)
    for s in weak:
        drive = s.get("kinetics") or {}
        if drive.get("thruster_seated") is False:
            return [f"tick {s['tick']}: the thruster is not seated in its cradle"]
        if drive.get("thruster_speed") == 0:
            return [f"tick {s['tick']}: the thruster is not turning"]
        if drive.get("screw_speed") == 0 and not braked(s["tick"]):
            return [f"tick {s['tick']}: the screw is not turning"]
        if drive.get("stress") is not None and drive.get("capacity") is not None and drive["stress"] > drive["capacity"]:
            return [f"tick {s['tick']}: stress {drive['stress']} is over capacity {drive['capacity']}"]
        wanted = "FORWARD" if dig(s, "command", "ahead") else "REVERSE"
        if drive.get("gearshift") not in (None, wanted):
            return [f"tick {s['tick']}: the gearshift is {drive['gearshift']}, the command needs {wanted}"]
    if faults := limited_screw_faults(samples, settings):
        s = faults[0]
        drive = s["kinetics"]
        state = governor(s)
        return [f"tick {s['tick']}: under LIMIT {state['Limit']:g} the screw turns at {drive['screw_speed']:g} "
                f"against {state['Limit'] * abs(drive['thruster_speed']):g} (the thruster's {drive['thruster_speed']:g})"]
    return []


def depth_error(sample: dict) -> float | None:
    nbt = computer(sample)
    if not nbt or nbt.get("Depth") is None or nbt.get("TargetDepth") is None:
        return None
    return abs(nbt["Depth"] - nbt["TargetDepth"])


def check_depth(samples: list[dict], settings: Settings) -> list[str]:
    def off(s: dict) -> bool:
        error = depth_error(s)
        return error is not None and error > settings.depth_error

    window = sustained(samples, off, settings.depth_seconds)
    if not window:
        return []
    inside = [s for s in samples if window[0] <= s["tick"] <= window[1]]
    nbt = computer(inside[-1])
    if nbt.get("Pumps") == 0:
        return [f"ticks {window[0]}-{window[1]}: depth is {depth_error(inside[-1]):.1f} off its target with Pumps 0"]
    if nbt.get("Fill") in (0, 100):
        return [f"ticks {window[0]}-{window[1]}: ballast Fill is stuck at {nbt['Fill']}"]
    writes = {dig(s, "helm", "nbt", "Writes") for s in inside}
    if all(dig(s, "helm", "nbt", "Mode") == "FOLLOW" for s in inside) and len(writes) == 1 and None not in writes:
        return [f"ticks {window[0]}-{window[1]}: in FOLLOW the helm wrote no new target"]
    return [f"ticks {window[0]}-{window[1]}: depth stayed {depth_error(inside[-1]):.1f} off its target"]


def check_seal_crew(samples: list[dict], settings: Settings) -> list[str]:
    for s in samples:
        if dig(s, "crew", "deaths", default=0) > 0:
            return [f"tick {s['tick']}: {s['crew']['deaths']} death(s) aboard"]
        if dig(s, "hull", "water_in_plot"):
            return [f"tick {s['tick']}: water in the plot"]
    window = sustained(samples, lambda s: dig(s, "hull", "hermetic") is False, settings.hermetic_grace_s)
    return [f"ticks {window[0]}-{window[1]}: the hull is not hermetic"] if window else []


def check_mass(samples: list[dict], settings: Settings) -> list[str]:
    uuids = sorted({s["uuid"] for s in samples})
    if len(uuids) > 1:
        return [f"the ship split: {len(uuids)} uuids in the run"]
    masses = [s["mass"] for s in samples if s.get("mass")]
    if masses and abs(masses[-1] - masses[0]) / masses[0] > settings.mass_drift:
        return [f"mass went from {masses[0]:g} to {masses[-1]:g}"]
    return []


def diagnose(samples: list[dict], settings: Settings | None = None) -> Diagnosis:
    """Run the cascade over a run's samples, which must be in time order."""
    settings = settings or Settings()
    status, terrain_evidence = ("unresolved", []) if not samples else terrain_status(samples, settings)

    def done(cause: str, evidence: list[str], **extra) -> Diagnosis:
        return Diagnosis(cause, status, evidence, **extra)

    if problems := check_invalid(samples, settings):
        return done(RUN_INVALID, problems)
    for cause, check in ((UNLOADED, check_unloaded), (CLOCK, check_clock)):
        if found := check(samples, settings):
            return done(cause, found)
    stall = find_stall(samples, settings)
    if check_contact(samples, settings):
        return done(TERRAIN_CONTACT, [*terrain_evidence, *check_mismatch(samples, settings)], stall=stall)
    if found := check_mismatch(samples, settings):
        return done(SENSING_MISMATCH, found)
    if status == "contact":
        return done(TERRAIN_CONTACT, terrain_evidence, stall=stall)
    if governed := check_governed(samples, stall, settings):
        return done(TERRAIN_GOVERNED, governed, stall=stall)
    for cause, check in ((PROPULSION, check_propulsion), (DEPTH, check_depth), (SEAL_CREW, check_seal_crew),
                         (MASS, check_mass)):
        if found := check(samples, settings):
            return settle(cause, found, status, terrain_evidence, stall)
    if stall:
        window = [f"stalled from tick {stall[0]} to {stall[1]} with no cause found"]
        return settle(UNKNOWN, window, status, terrain_evidence, stall, samples[-DUMP_SAMPLES:], terrain_track(samples))
    return done(HEALTHY, [])


def terrain_track(samples: list[dict]) -> list[dict]:
    """Per sample: where the ship was, its keel and both sources' floor and clearance; e2e.dump.write_dump draws it."""
    track = []
    for s in samples:
        if not s.get("loaded", True):
            continue
        track.append({"tick": s["tick"], "x": s["pos"][0], "z": s["pos"][2], "keel": s.get("keel_min_y"),
                      "mod_floor": s.get("floor_below"), "mod_clearance": s.get("clearance_below"),
                      "oracle_floor": dig(s, "oracle", "floor_below"), "oracle_clearance": dig(s, "oracle", "clearance"),
                      "hspeed": s.get("hspeed")})
    return track


def settle(cause: str, evidence: list[str], status: str, terrain_evidence: list[str], stall, dump=None,
           track=None) -> Diagnosis:
    """Apply the hard rule: a cause after the terrain steps stands only over a clear terrain verdict."""
    dump, track = dump or [], track or []
    if status == "clear":
        return Diagnosis(cause, status, evidence, stall=stall, dump=dump, track=track)
    return Diagnosis(TERRAIN_UNRESOLVED, status, [*evidence, *terrain_evidence], stall=stall, rewritten_from=cause,
                     dump=dump, track=track)
