"""Chapter 1's voyage: from the start sub to the first dome's airlock, the way a player would drive it."""

from __future__ import annotations

import start_sub
from e2e import helmsim, helmsman, pregen, route
from e2e.scenarios import scenario
from e2e.scenarios.context import Context
from e2e.scenarios.sub import launch_phase
from e2e.ship import Flight, forward_lever

ARRIVE_BLOCKS = 20.0
PATIENCE = 1.6
EXTRA_S = 60.0


def steer(flight: Flight, waypoints: helmsman.Waypoints):
    """A callback for Flight.run that points the bow at the next waypoint with the PORT and STBD levers."""
    held = {"PORT": False, "STBD": False}

    def keeper(sample: dict) -> None:
        wanted = waypoints.steer(sample)
        for lever, on in wanted.items():
            if held[lever] != on:
                flight.set_lever(lever, on)
                held[lever] = on
    return keeper


def voyage(ctx: Context, name: str) -> None:
    ctx.require("helm_set")
    spec = route.parse_route(name)
    consts = helmsim.load_constants()
    field, failed, _ = pregen.pregenerated_floor(route.route_bounds(spec), ctx.options.java, ctx.options.seed)
    ctx.check("the corridor generated without chunk errors", not failed, f"{len(failed)} failed" if failed else "")
    report = route.check_route(field, spec, "follow", consts)
    print(report.line, flush=True)
    ctx.check("route-check preflight: the floor allows the route", report.ok, report.line)
    if not report.ok:
        return
    world = ctx.boot()
    flight = ctx.start_flight(world)
    launch_phase(ctx, flight)
    airlock = (start_sub.FIRST_AIRLOCK[0], start_sub.FIRST_AIRLOCK[2])
    waypoints = helmsman.Waypoints([*(tuple(p) for p in spec.points[1:-1]), airlock])
    flight.set_lever("FOLLOW", True)
    flight.set_lever("GOVERNOR", True)
    flight.set_lever(forward_lever(), True)
    limit = report.sim.eta_s * PATIENCE + EXTRA_S
    flight.run(limit, on_sample=steer(flight, waypoints),
               until=lambda s: waypoints.arrived((s["pos"][0], s["pos"][2]), ARRIVE_BLOCKS))
    here = (flight.last["pos"][0], flight.last["pos"][2])
    gap = ((here[0] - airlock[0]) ** 2 + (here[1] - airlock[1]) ** 2) ** 0.5
    ctx.check(f"the ship arrives within {ARRIVE_BLOCKS:g} blocks of the first airlock", gap <= ARRIVE_BLOCKS,
              f"{gap:.0f} blocks from {airlock} after {(flight.last['tick'] - flight.samples[0]['tick']) / 20:.0f} s")
    known = [s["oracle"]["clearance"] for s in flight.after_launch_phase() if s.get("oracle", {}).get("known")]
    ctx.check("the oracle's minimum clearance is at least 2", bool(known) and min(known) >= 2.0,
              f"minimum {min(known, default=float('nan')):.2f}")
    ctx.terrain_budget(flight, allow=("TERRAIN_GOVERNED",))


@scenario("ch1.voyage_south", "FOLLOW with the forward lever latched and a heading keeper, round the ridge to the airlock",
          requires=("helm_set",), moving=True)
def voyage_south(ctx: Context) -> None:
    voyage(ctx, "south")


@scenario("ch1.voyage_straight", "the same, straight over the ridge", requires=("helm_set",), moving=True)
def voyage_straight(ctx: Context) -> None:
    voyage(ctx, "straight")
