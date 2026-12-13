"""The way down to a vent field: the start sub drives to the nearest ravine, descends into it with the helm's own
FOLLOW and GOVERNOR on, runs the ravine to its chamber and settles over the field, and a diver steps out there."""

from __future__ import annotations

import math

import vent_sites
import world_layers
from e2e import helmsim, helmsman
from e2e.scenarios import scenario
from e2e.scenarios.context import Context
from e2e.scenarios.sub import brake_episodes, governor_of, launch_phase
from e2e.scenarios.voyage import steer
from e2e.ship import Flight, forward_lever
from e2e.telemetry import parse_json

ARRIVE_BLOCKS = 25.0
PATIENCE = 2.0
EXTRA_S = 300.0
# The ravine's first stretch: where the route leaves the plain, in blocks of the path's length from the north chamber.
ENTRY_STEP = 5
PLAIN_LANE_Z = -290
ENTRY_OFFSET = 75
STOPS_ALLOWED = 6
SETTLE_S = 20.0
SETTLE_BAND = 12.0


def waypoints() -> list[tuple[float, float]]:
    """From the start, round the first dome's basin on the north side, to a point on the plain beside the ravine that
    ends at the nearest chamber, then down the ravine's centre line to that chamber."""
    chamber = vent_sites.site(0, 0)
    source = next(cell for cell in ((0, -1), (-1, 0)) if world_layers.ravine_target(*cell) == (0, 0))
    path = world_layers.ravine_path(*source, steps=24)
    entry = next(p for p in path if p[1] >= PLAIN_LANE_Z + 60)
    beside = (entry[0] - ENTRY_OFFSET, PLAIN_LANE_Z + 60)
    ahead = [p for p in path if p[1] > entry[1] and math.dist(p, chamber) > 30]
    return [(2.0, 0.0), (2.0, float(PLAIN_LANE_Z)), (beside[0] - 150, float(PLAIN_LANE_Z)), beside, entry, *ahead, (float(chamber[0]), float(chamber[1]))]


@scenario("sub.ravine_descent", "the start sub descends into a ravine with FOLLOW and GOVERNOR on, runs it to its vent chamber and settles "
          "over the field 400 m down, and a diver in the steel-lined suit stands there while the copper suit does not",
          requires=("helm_set",), moving=True)
def ravine_descent(ctx: Context) -> None:
    world = ctx.boot()
    chamber = vent_sites.site(0, 0)
    flight = ctx.start_flight(world)
    launch_phase(ctx, flight)
    points = waypoints()
    route = helmsman.Waypoints(points[1:])
    flight.set_lever("FOLLOW", True)
    flight.set_lever("GOVERNOR", True)
    flight.set_lever(forward_lever(), True)
    length = helmsim.Route(tuple(points)).length
    limit = length / helmsim.load_constants().plant.cruise_mps * PATIENCE + EXTRA_S
    flight.run(limit, on_sample=steer(flight, route),
               until=lambda s: route.arrived((s["pos"][0], s["pos"][2]), ARRIVE_BLOCKS))
    here = flight.last["pos"]
    gap = math.hypot(here[0] - chamber[0], here[2] - chamber[1])
    flown = flight.after_launch_phase()
    ctx.check(f"the ship arrives within {ARRIVE_BLOCKS:g} blocks of the vent field at {chamber}", gap <= ARRIVE_BLOCKS,
              f"{gap:.0f} blocks away at y {here[1]:.0f} after {(flight.last['tick'] - flight.samples[0]['tick']) / 20:.0f} s")
    deepest = min(s["keel_min_y"] for s in flown)
    ctx.check("the ship went down the ravine to within a few blocks of the chamber floor", deepest <= vent_sites.FLOOR_Y + 12,
              f"deepest keel {deepest:.1f}, floor {vent_sites.FLOOR_Y}")
    known = [s["oracle"]["clearance"] for s in flown if s.get("oracle", {}).get("known")]
    ctx.check("the oracle's minimum clearance is at least 1", bool(known) and min(known) >= 1.0,
              f"minimum {min(known, default=float('nan')):.2f}")
    hull = flight.last["hull"]
    ctx.check("no cracks and no breach at the bottom", hull["cracks"] == 0 and not hull["breached"], str(hull))
    ctx.check("the hull's rating carries the ship to the floor with the helm's margin", hull["limit"] >= world_layers.SEA_LEVEL - vent_sites.FLOOR_Y + 10,
              f"hull limit {hull['limit']}")
    ctx.check("the ship stays one ship, loaded, all the way down", len({s["uuid"] for s in flight.samples}) == 1
              and all(s["loaded"] for s in flight.samples))
    report_governor_down(ctx, flown)
    # The helm's target runs ahead of a ship that can only sink so fast, so the servo sits at full ballast for the whole descent.
    ctx.terrain_budget(flight, allow=("TERRAIN_GOVERNED", "DEPTH"))
    settle(ctx, flight)
    divers(ctx, world, chamber)


def report_governor_down(ctx: Context, flown: list[dict]) -> None:
    states = [governor_of(s).get("State") for s in flown]
    counts = {state: states.count(state) for state in ("CLEAR", "LIMIT", "BRAKE", "OFF")}
    stops = brake_episodes(flown)
    print(f"governor on the way down: {counts}, {stops} stops", flush=True)
    ctx.note(ravine_governor_samples=counts, ravine_governor_stops=stops)
    ctx.check(f"the governor stops at most {STOPS_ALLOWED} times on the way", stops <= STOPS_ALLOWED, f"{stops} stops")


def settle(ctx: Context, flight: Flight) -> None:
    flight.set_lever(forward_lever(), False)
    held = flight.run(SETTLE_S)
    speeds = [s["hspeed"] for s in held[-5:]]
    ctx.check("the ship settles over the field and stays there", max(speeds) < 0.5, f"speeds {[round(v, 2) for v in speeds]}")


def divers(ctx: Context, world, chamber: tuple[int, int]) -> None:
    x, z = chamber[0] + 20, chamber[1]
    results = {}
    for lined in (False, True):
        reply = world.server.rcon(f"execute in minecraft:overworld positioned {x} {vent_sites.FLOOR_Y} {z} run packpack probe suit {str(lined).lower()}",
                                  resend=True)
        results[lined] = parse_json(reply)
    ctx.note(ravine_suit={"copper": results[False], "steel_lined": results[True]})
    ctx.check("the plain copper suit is crushed on the chamber floor (the fake diver's slowness stands for the damage)",
              results[False]["in_water"] and results[False]["slowed"], str(results[False]))
    ctx.check("the steel-lined suit holds there", results[True]["in_water"] and not results[True]["slowed"], str(results[True]))
