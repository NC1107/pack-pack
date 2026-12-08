"""Route preflight: can the relic sub get along a route, before anyone flies it?

The floor comes from region files (terrain.py), the helm's laws are replayed over it (helmsim.py),
and the answer is one line: ROUTE OK or ROUTE BLOCKED. No mod code and no client is involved, so a
blocked route is a fact about the world and not about the sub.
"""

from __future__ import annotations

import math
import tomllib
from dataclasses import dataclass
from pathlib import Path

from e2e import helmsim
from e2e.helmsim import ARRIVED, CONTACT, UNMAPPED, Constants, Route, SimResult
from e2e.result import REPO
from e2e.terrain import Heightfield

ROUTES_TOML = REPO / "tests" / "e2e" / "routes.toml"
MARGIN = 64
MAX_BRAKED_S = 30.0
MAX_LIMITED_S = 120.0
MIN_CLEARANCE = 1.0
# How far west of the first airlock a route's last point is: the door faces the world origin and the hull reaches 12
# blocks ahead of the pose point, so the sub ends clear of the dome's glass.
AIRLOCK_STANDOFF = 15


@dataclass(frozen=True)
class Start:
    floor: int
    box: tuple[int, int, int, int]


def load_routes(path: Path = ROUTES_TOML) -> dict:
    return tomllib.loads(path.read_text("utf-8"))


def named_route(name: str, path: Path = ROUTES_TOML) -> Route:
    routes = load_routes(path)["routes"]
    if name not in routes:
        raise ValueError(f"no route {name!r} in {path.name}; known: {', '.join(routes)}")
    return Route(tuple(tuple(point) for point in routes[name]["points"]))


def parse_route(spec: str, path: Path = ROUTES_TOML) -> Route:
    """A name from routes.toml, or waypoints as "x,z;x,z;..."."""
    if "," not in spec:
        return named_route(spec, path)
    try:
        return Route(tuple(tuple(float(v) for v in pair.split(",")) for pair in spec.split(";")))
    except ValueError as error:
        raise ValueError(f"cannot read route {spec!r}: expected a name or x,z;x,z;...") from error


def parse_mode(spec: str) -> tuple[str, float | None]:
    """follow, flat, or hold:<depth in metres as the onboard computer shows it>."""
    if spec in ("follow", "flat", "hold"):
        return spec, None
    if spec.startswith("hold:"):
        return "hold", float(spec.split(":", 1)[1])
    raise ValueError(f"unknown mode {spec!r}: expected follow, flat, hold or hold:<metres>")


def load_start(path: Path = ROUTES_TOML) -> Start:
    start = load_routes(path)["start"]
    return Start(start["floor"], tuple(start["box"]))


def to_airlock(spec: Route, airlock: tuple[int, int]) -> Route:
    """The route as it is flown for a seed: its waypoints, then the pose point the standoff west of that seed's door."""
    return Route((*spec.points[:-1], (airlock[0] - AIRLOCK_STANDOFF, airlock[1])))


def route_bounds(route: Route, margin: int = MARGIN) -> tuple[int, int, int, int]:
    xs, zs = [p[0] for p in route.points], [p[1] for p in route.points]
    return int(min(xs)) - margin, int(min(zs)) - margin, int(max(xs)) + margin, int(max(zs)) + margin


def start_keel(field: Heightfield, route: Route, consts: Constants) -> float:
    """The keel after the launch phase: launch_clearance over the floor under the hull. NaN off the map."""
    x, z = route.points[0]
    heading = route.heading_at_start()
    under = helmsim.sense_under(field, consts.hull, x, z, math.cos(heading), math.sin(heading))
    return under + consts.governor.launch_clearance


def unmapped(field: Heightfield, route: Route, consts: Constants, step: float = 2.0) -> list[tuple[int, int]]:
    """Points along the route where the hull's footprint is not all on the heightfield."""
    missing = []
    for (x0, z0), (x1, z1) in zip(route.points, route.points[1:], strict=False):
        length = math.dist((x0, z0), (x1, z1))
        ux, uz = (x1 - x0) / length, (z1 - z0) / length
        for i in range(int(length // step) + 1):
            x, z = x0 + ux * i * step, z0 + uz * i * step
            if math.isnan(helmsim.sense_under(field, consts.hull, x, z, ux, uz)):
                missing.append((round(x), round(z)))
    return missing


@dataclass
class RouteReport:
    ok: bool
    line: str
    options: list[str]
    sim: SimResult
    checks: dict[str, bool]


def check_route(field: Heightfield, route: Route, mode_spec: str, consts: Constants, governor_on: bool = True,
                keel: float | None = None) -> RouteReport:
    mode, hold_depth = parse_mode(mode_spec)
    gaps = unmapped(field, route, consts)
    if gaps:
        return unmapped_report(field, gaps)
    keel = start_keel(field, route, consts) if keel is None else keel
    sim = helmsim.simulate(field, route, mode, consts, keel, governor_on=governor_on, hold_depth=hold_depth)
    checks = {
        "floor mapped under the whole route": sim.outcome != UNMAPPED,
        "route reached": sim.outcome == ARRIVED,
        "no floor contact": sim.outcome != CONTACT and sim.min_clearance >= 0,
        f"clearance at least {MIN_CLEARANCE:g}": sim.min_clearance >= MIN_CLEARANCE,
        f"braked at most {MAX_BRAKED_S:g} s": sim.braked_s <= MAX_BRAKED_S,
        f"limited at most {MAX_LIMITED_S:g} s": sim.limited_s <= MAX_LIMITED_S,
    }
    if sim.outcome == ARRIVED:
        line = (f"ROUTE OK min_clearance {sim.min_clearance:.1f} at ({sim.min_at[0]},{sim.min_at[1]}) "
                f"braked {sim.braked_s:.0f} s limited {sim.limited_s:.0f} s eta {sim.eta_s:.0f} s")
        options = []
    else:
        floor = "?" if sim.floor_y is None else f"{sim.floor_y:+d}"
        keel = "?" if sim.keel is None else f"{sim.keel:+.1f}"
        at = sim.floor_at or sim.min_at
        line = f"ROUTE BLOCKED floor y={floor} at ({at[0]},{at[1]}) keel {keel} clearance {sim.min_clearance:+.1f}"
        options = blocked_options(mode, sim, field)
    return RouteReport(sim.outcome == ARRIVED, line, options, sim, checks)


def unmapped_report(field: Heightfield, gaps: list[tuple[int, int]]) -> RouteReport:
    """A route the heightfield does not cover is not checked at all, so it fails rather than passing on air."""
    x0, z0, x1, z1 = field.bounds
    first = gaps[0]
    line = f"ROUTE UNMAPPED at ({first[0]},{first[1]}): the floor is known for x {x0}..{x1 - 1}, z {z0}..{z1 - 1}"
    sim = SimResult(UNMAPPED, math.nan, first, 0.0, 0.0, reason=f"{len(gaps)} route point(s) off the heightfield")
    options = ["read a heightfield that covers the route and the hull around it (--pregen or --world)"]
    return RouteReport(False, line, options, sim, {"floor mapped under the whole route": False})


def blocked_options(mode: str, sim: SimResult, field: Heightfield) -> list[str]:
    options = []
    if sim.floor_at and (block := field.block(*sim.floor_at)):
        hint = "; if the hull passes through it in game, its collision changed: run tools/e2e_run.py soft-blocks --update"
        options.append(f"the obstacle's top block is {block}{hint}")
    if mode != "follow":
        options.append("fly it with --mode follow, which climbs over rising floor")
    if sim.outcome != CONTACT:
        options.append(f"the governor stopped the sub: {sim.reason}")
    options.append("pick another route in tests/e2e/routes.toml, for example south, which keeps to the low floor")
    return options
