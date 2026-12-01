"""A replay of the relic helm's depth and terrain governor laws over a heightfield.

The laws are small pure functions of numbers, evaluated at a fixed rate, so the Java helm can implement
the same arithmetic and the two can be held to the same cases (tests/e2e/fixtures/governor_cases.json).
Everything here works in keel space: y is the world height of the hull's lowest point, and a floor
"surface" is the top face of the highest hard block of a column (its tops value + 1).

Constants come from helm_constants.json, which the Java helm loads from its classpath too. A few
plant details the file does not carry yet (gain, acceleration lag, trim band) are optional keys of its
"plant" section with the defaults below; the file is the place to calibrate them.
"""

from __future__ import annotations

import json
import math
from collections.abc import Callable
from dataclasses import dataclass, field, fields
from pathlib import Path

import numpy as np

from e2e.terrain import Heightfield
from e2e.result import REPO

CONSTANTS_PATH = REPO / "tools" / "tweaks-mod" / "src" / "main" / "resources" / "packpack" / "helm_constants.json"
TICK = 0.05
# A stopped sub is treated as moving this fast by the climb budget, so it can always start to move.
V_FLOOR = 0.25
ARRIVED, CONTACT, STALLED, UNMAPPED = "arrived", "contact", "stalled", "unmapped"
REASONS = ("ballast_blow", "unloaded", "wall", "rising_ground")


@dataclass(frozen=True)
class Depth:
    clearance_default: float = 5
    clearance_min: float = 4
    clearance_max: float = 16
    nudge_m: float = 1
    nudge_every_ticks: int = 10
    ceiling_y: float = 176
    surface_y: float = 186
    hull_margin: float = 10
    keel_to_depth_ref: float = 0.0
    write_every_ticks: int = 10


@dataclass(frozen=True)
class Governor:
    lookahead_s: float = 6.0
    lookahead_min: float = 16
    lookahead_max: float = 48
    step: int = 2
    columns: int = 5
    c_min: float = 2
    vy_climb: float = 1.3
    lag_s: float = 2.0
    stop_tau_s: float = 0.6
    bumper_margin: float = 3
    release_ticks: int = 20
    launch_clearance: float = 3
    check_every_ticks: int = 10


@dataclass(frozen=True)
class Plant:
    vb: float = 2.0
    fill_lag_s: float = 4.0
    tau_vy: float = 1.0
    cruise_mps: float = 3.2
    gain: float = 0.6
    accel_tau_s: float = 2.0
    trim_band: float = 2.0
    trim_speed: float = 0.6


@dataclass(frozen=True)
class Hull:
    """Where the hull is around the pose point, from the hull geometry in the spec (the 25 long cigar)."""

    bow: float = 12.0
    stern: float = 13.0
    beam: float = 11.0
    sail_top: float = 14.0
    sail_ray: float = 11.0
    hull_limit: float = 400.0


@dataclass(frozen=True)
class Yaw:
    omega_max: float = 0.21


@dataclass(frozen=True)
class Constants:
    yaw: Yaw = field(default_factory=Yaw)
    depth: Depth = field(default_factory=Depth)
    governor: Governor = field(default_factory=Governor)
    plant: Plant = field(default_factory=Plant)
    hull: Hull = field(default_factory=Hull)
    frequencies: dict = field(default_factory=dict)


def _section(cls, raw: dict):
    names = {f.name for f in fields(cls)}
    return cls(**{k: v for k, v in raw.items() if k in names})


def load_constants(path: Path = CONSTANTS_PATH) -> Constants:
    raw = json.loads(Path(path).read_text("utf-8"))
    return Constants(yaw=_section(Yaw, raw.get("yaw", {})), depth=_section(Depth, raw.get("depth", {})), governor=_section(Governor, raw.get("governor", {})),
                     plant=_section(Plant, raw.get("plant", {})), frequencies=raw.get("frequencies", {}))


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def lookahead_distance(gov: Governor, v_h: float) -> float:
    return clamp(gov.lookahead_s * v_h, gov.lookahead_min, gov.lookahead_max)


# ---- depth laws ------------------------------------------------------------------------------------------

def depth_to_keel(depth: Depth, depth_m: float) -> float:
    """Keel height for a depth as the onboard computer shows it (metres below the surface)."""
    return depth.surface_y - depth_m - depth.keel_to_depth_ref


def keel_to_depth(depth: Depth, keel_y: float) -> float:
    return depth.surface_y - keel_y - depth.keel_to_depth_ref


def follow_target(depth: Depth, hull: Hull, floor_max: float, clearance: float | None = None) -> float:
    """FOLLOW: the keel height that clears the highest floor surface under and ahead of the hull.
    The floor clamp keeps 3 blocks, the sail ceiling and the hull's rated depth cap how far down or up it goes."""
    clearance = depth.clearance_default if clearance is None else clamp(clearance, depth.clearance_min,
                                                                       depth.clearance_max)
    target = max(floor_max + clearance, floor_max + 3.0)
    deepest = depth_to_keel(depth, hull.hull_limit - depth.hull_margin)
    target = max(target, deepest)
    return min(target, depth.ceiling_y - hull.sail_top)


def hold_target(depth: Depth, hull: Hull, held_keel: float) -> float:
    """HOLD: the captured keel height, kept inside the sail ceiling and the hull's rated depth."""
    deepest = depth_to_keel(depth, hull.hull_limit - depth.hull_margin)
    return min(max(held_keel, deepest), depth.ceiling_y - hull.sail_top)


def should_write(written: float | None, target: float, depth: Depth) -> bool:
    """The helm writes TargetDepth into the computer only when it moved by the nudge or more."""
    return written is None or abs(target - written) >= depth.nudge_m


# ---- terrain governor ------------------------------------------------------------------------------------

@dataclass(frozen=True)
class GovState:
    braking: bool = False
    reason: str | None = None
    clear_ticks: int = 0


@dataclass(frozen=True)
class GovInput:
    """What one governor check sees. `samples` are (distance from the bow, highest floor surface across
    the beam) pairs along the velocity, NaN where the chunk is not loaded; `walls` maps a ray name to the
    distance of its first hit within its range, or None."""

    keel: float
    v_h: float
    samples: tuple[tuple[float, float], ...] = ()
    walls: dict[str, float | None] = field(default_factory=dict)
    launching: bool = False
    clearance_below: float | None = None


def rising_ground(gov: Governor, inp: GovInput) -> bool:
    """G1: some sample ahead needs a climb the sub cannot make before it gets there."""
    v = max(inp.v_h, V_FLOOR)
    for distance, surface in inp.samples:
        need = surface + gov.c_min - inp.keel
        if need > 0 and need > gov.vy_climb * (distance / v - gov.lag_s):
            return True
    return False


def wall_hit(gov: Governor, inp: GovInput) -> bool:
    """G2: a bumper ray hits inside the distance the sub needs to stop, plus the margin."""
    reach = inp.v_h * gov.stop_tau_s + gov.bumper_margin
    return any(hit is not None and hit <= reach for hit in inp.walls.values())


def governor_reason(gov: Governor, inp: GovInput) -> str | None:
    if inp.launching and (inp.clearance_below is None or inp.clearance_below < gov.launch_clearance):
        return "ballast_blow"
    if any(math.isnan(surface) for _, surface in inp.samples):
        return "unloaded"
    if wall_hit(gov, inp):
        return "wall"
    if rising_ground(gov, inp):
        return "rising_ground"
    return None


def governor_step(gov: Governor, state: GovState, inp: GovInput) -> GovState:
    """One check, every check_every_ticks. A brake is held until release_ticks have passed clear."""
    reason = governor_reason(gov, inp)
    if reason:
        return GovState(True, reason, 0)
    if not state.braking:
        return GovState()
    clear = state.clear_ticks + gov.check_every_ticks
    return GovState() if clear >= gov.release_ticks else GovState(True, state.reason, clear)


# ---- plant -----------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Motion:
    """The Deep Seas ballast servo and the hull's vertical and forward response, one fixed step at a time."""

    keel: float
    fill: float = 0.5
    vy: float = 0.0
    v_h: float = 0.0


def plant_step(plant: Plant, state: Motion, target_keel: float, dt: float = TICK) -> Motion:
    err = target_keel - state.keel
    cap = plant.vb
    if abs(err) > plant.trim_band:
        vdes = clamp(plant.gain * err, -cap, cap)
    else:
        vdes = clamp(plant.gain * err, -plant.trim_speed, plant.trim_speed)
    fill_goal = 0.5 - vdes / (2 * plant.vb)
    fill_rate = dt / plant.fill_lag_s
    fill = state.fill + clamp(fill_goal - state.fill, -fill_rate, fill_rate)
    vy_goal = vdes if abs(err) <= plant.trim_band else (0.5 - fill) * 2 * plant.vb
    vy = state.vy + (vy_goal - state.vy) * dt / plant.tau_vy
    return Motion(state.keel + vy * dt, fill, vy, state.v_h)


def speed_step(plant: Plant, gov: Governor, v_h: float, ahead: bool, braking: bool, dt: float = TICK) -> float:
    goal = plant.cruise_mps if ahead and not braking else 0.0
    tau = gov.stop_tau_s if braking else plant.accel_tau_s
    return max(0.0, v_h + (goal - v_h) * dt / tau)


# ---- sensing over a heightfield --------------------------------------------------------------------------

def lateral_offsets(hull: Hull, columns: int) -> np.ndarray:
    return np.linspace(-hull.beam / 2, hull.beam / 2, columns)


def column_points(x: float, z: float, ux: float, uz: float, distances: np.ndarray, lateral: np.ndarray):
    """World x and z of a grid: each distance along the heading, each lateral offset across it."""
    d, lat = np.meshgrid(distances, lateral, indexing="ij")
    return x + ux * d - uz * lat, z + uz * d + ux * lat


def max_surface(field_: Heightfield, x: float, z: float, ux: float, uz: float, distances: np.ndarray,
                lateral: np.ndarray) -> np.ndarray:
    """Highest floor surface across the beam at each distance, NaN if any column there is unknown."""
    xs, zs = column_points(x, z, ux, uz, distances, lateral)
    return _nan_max(field_.surface(xs, zs))


def _nan_max(grid: np.ndarray) -> np.ndarray:
    unknown = np.isnan(grid).any(axis=1)
    return np.where(unknown, np.nan, np.nanmax(np.where(np.isnan(grid), -np.inf, grid), axis=1))


def sense_ahead(field_: Heightfield, gov: Governor, hull: Hull, x: float, z: float, ux: float, uz: float,
                v_h: float) -> tuple[tuple[float, float], ...]:
    """Samples from the bow forward to the look-ahead distance, every `step` blocks."""
    reach = lookahead_distance(gov, v_h)
    distances = np.arange(gov.step, reach + 1e-9, gov.step)
    bx, bz = x + ux * hull.bow, z + uz * hull.bow
    surfaces = max_surface(field_, bx, bz, ux, uz, distances, lateral_offsets(hull, gov.columns))
    return tuple(zip(distances.tolist(), surfaces.tolist(), strict=True))


def sense_under(field_: Heightfield, hull: Hull, x: float, z: float, ux: float, uz: float) -> float:
    """Highest floor surface under the hull's whole footprint, NaN if any of it is off the map."""
    distances = np.arange(-hull.stern, hull.bow + 1e-9, 1.0)
    lateral = np.arange(-hull.beam / 2, hull.beam / 2 + 1e-9, 1.0)
    xs, zs = column_points(x, z, ux, uz, distances, lateral)
    surfaces = field_.surface(xs, zs)
    return float("nan") if np.isnan(surfaces).any() else float(surfaces.max())


def sense_walls(field_: Heightfield, gov: Governor, hull: Hull, keel: float, x: float, z: float,
                ux: float, uz: float, v_h: float) -> dict[str, float | None]:
    """First distance from the bow at which each bumper ray meets a column of floor as high as the ray."""
    reach = v_h * gov.stop_tau_s + gov.bumper_margin
    distances = np.arange(0.0, reach + 1e-9, 1.0)
    bx, bz = x + ux * hull.bow, z + uz * hull.bow
    rays = {"port": (-hull.beam / 2, keel + 1), "centre": (0.0, keel + 1), "starboard": (hull.beam / 2, keel + 1),
            "sail": (0.0, keel + hull.sail_ray)}
    walls: dict[str, float | None] = {}
    for name, (lateral, height) in rays.items():
        xs, zs = column_points(bx, bz, ux, uz, distances, np.array([lateral]))
        surface = field_.surface(xs[:, 0], zs[:, 0])
        hits = np.nonzero(np.nan_to_num(surface, nan=-np.inf) > height)[0]
        walls[name] = float(distances[hits[0]]) if len(hits) else None
    return walls


# ---- the replay ------------------------------------------------------------------------------------------

SWITCH_RADIUS = 12.0
ARRIVE_RADIUS = 10.0


@dataclass(frozen=True)
class Route:
    """Waypoints of the sub's pose point. The pilot steers at the next one, so corners are cut and
    the heading takes time to swing round, as it does with the council gyro."""

    points: tuple[tuple[float, float], ...]

    def __post_init__(self):
        if len(self.points) < 2:
            raise ValueError("a route needs at least two points")

    @property
    def length(self) -> float:
        return float(sum(math.dist(a, b) for a, b in zip(self.points, self.points[1:], strict=False)))

    def heading_at_start(self) -> float:
        (x0, z0), (x1, z1) = self.points[:2]
        return math.atan2(z1 - z0, x1 - x0)


@dataclass
class SimResult:
    outcome: str
    min_clearance: float
    min_at: tuple[int, int]
    governed_s: float
    eta_s: float
    floor_y: int | None = None
    floor_at: tuple[int, int] | None = None
    keel: float | None = None
    reason: str = ""
    trace: list[dict] = field(default_factory=list)


def wrap(angle: float) -> float:
    return (angle + math.pi) % (2 * math.pi) - math.pi


def simulate(field_: Heightfield, route: Route, mode: str, consts: Constants, start_keel: float,
             governor_on: bool = True, hold_depth: float | None = None, max_seconds: float | None = None,
             stall_seconds: float = 30.0, trace_every_s: float = 1.0,
             on_tick: Callable[[dict], None] | None = None) -> SimResult:
    """Fly the route with one of the modes: "follow", "hold" (at hold_depth metres, or the start keel) or "flat"
    (no depth control at all, as the old saucer flew), with AHEAD held all the way."""
    gov, plant, depth, hull = consts.governor, consts.plant, consts.depth, consts.hull
    held_keel = start_keel if hold_depth is None else depth_to_keel(depth, hold_depth)
    max_seconds = max_seconds or 4 * route.length / plant.cruise_mps + 120
    x, z = route.points[0]
    heading, waypoint = route.heading_at_start(), 1
    state, gov_state = Motion(keel=start_keel), GovState()
    target, written = start_keel, None
    tick, governed_ticks, stopped_ticks = 0, 0, 0
    min_clearance, min_at = math.inf, (round(x), round(z))
    trace: list[dict] = []
    while True:
        ux, uz = math.cos(heading), math.sin(heading)
        if tick % gov.check_every_ticks == 0 and mode != "flat":
            samples = sense_ahead(field_, gov, hull, x, z, ux, uz, state.v_h)
            under = sense_under(field_, hull, x, z, ux, uz)
            if governor_on:
                inp = GovInput(state.keel, state.v_h, samples,
                               sense_walls(field_, gov, hull, state.keel, x, z, ux, uz, state.v_h))
                gov_state = governor_step(gov, gov_state, inp)
            if mode == "follow":
                known = [surface for _, surface in samples if not math.isnan(surface)]
                floor_max = max(known + ([] if math.isnan(under) else [under]), default=math.nan)
                wanted = None if math.isnan(floor_max) else follow_target(depth, hull, floor_max)
            else:
                wanted = hold_target(depth, hull, held_keel)
            if wanted is not None and should_write(written, wanted, depth):
                written = target = wanted

        state = plant_step(plant, state, target)
        v_h = speed_step(plant, gov, state.v_h, True, gov_state.braking)
        state = Motion(state.keel, state.fill, state.vy, v_h)
        while waypoint < len(route.points) - 1 and math.dist((x, z), route.points[waypoint]) < SWITCH_RADIUS:
            waypoint += 1
        want = math.atan2(route.points[waypoint][1] - z, route.points[waypoint][0] - x)
        step = consts.yaw.omega_max * TICK
        heading += clamp(wrap(want - heading), -step, step)
        x, z = x + v_h * math.cos(heading) * TICK, z + v_h * math.sin(heading) * TICK
        tick += 1
        governed_ticks += gov_state.braking
        stopped_ticks = stopped_ticks + 1 if gov_state.braking and v_h < 0.05 else 0

        ux, uz = math.cos(heading), math.sin(heading)
        under = sense_under(field_, hull, x, z, ux, uz)
        if math.isnan(under):
            return SimResult(UNMAPPED, round(min_clearance, 2), (round(x), round(z)), governed_ticks * TICK, tick * TICK,
                             keel=round(state.keel, 1), reason=f"the hull left the mapped floor at ({round(x)},{round(z)})",
                             trace=trace)
        clearance = state.keel - under
        if clearance < min_clearance:
            min_clearance, min_at = clearance, (round(x), round(z))
        t = tick * TICK
        if tick % round(trace_every_s / TICK) == 0:
            row = {"t": round(t, 2), "x": round(x, 1), "z": round(z, 1), "heading": round(math.degrees(heading), 1),
                   "keel": round(state.keel, 2), "floor": round(under, 1),
                   "clearance": round(clearance, 2), "v": round(v_h, 2), "brake": gov_state.braking,
                   "reason": gov_state.reason}
            trace.append(row)
            if on_tick:
                on_tick(row)
        governed_s = governed_ticks * TICK
        if clearance < 0:
            top, fx, fz = highest_column(field_, hull, x, z, ux, uz)
            return SimResult(CONTACT, round(clearance, 2), (round(x), round(z)), governed_s, t, top, (fx, fz),
                             round(state.keel, 1), f"hull meets floor y={top} at ({fx},{fz})", trace)
        if math.dist((x, z), route.points[-1]) < ARRIVE_RADIUS:
            return SimResult(ARRIVED, round(min_clearance, 2), min_at, governed_s, t, trace=trace)
        if stopped_ticks * TICK >= stall_seconds or t >= max_seconds:
            why = gov_state.reason or "no progress"
            reason = f"stopped by the governor ({why})" if gov_state.braking else "ran out of time"
            top, fx, fz = highest_column(field_, hull, x + ux * hull.bow, z + uz * hull.bow, ux, uz)
            return SimResult(STALLED, round(min_clearance, 2), (round(x), round(z)), governed_s, t, top, (fx, fz),
                             round(state.keel, 1), f"{reason} at ({round(x)},{round(z)})", trace)


def highest_column(field_: Heightfield, hull: Hull, x: float, z: float, ux: float, uz: float) -> tuple[int, int, int]:
    """The top block y and x, z of the highest floor column under the hull."""
    distances = np.arange(-hull.stern, hull.bow + 1e-9, 1.0)
    lateral = np.arange(-hull.beam / 2, hull.beam / 2 + 1e-9, 1.0)
    xs, zs = column_points(x, z, ux, uz, distances, lateral)
    surfaces = field_.surface(xs, zs)
    if np.isnan(surfaces).all():
        return 0, round(x), round(z)
    i = np.unravel_index(np.nanargmax(surfaces), surfaces.shape)
    return int(surfaces[i]) - 1, int(np.floor(xs[i])), int(np.floor(zs[i]))
