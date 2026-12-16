"""Chapter 1's voyage: from the start sub to the first dome's airlock, the way a player would drive it."""

from __future__ import annotations

from e2e import airlock as airlock_mod
from e2e import helmsim, helmsman, pregen, route
from e2e.scenarios import scenario
from e2e.scenarios.context import Context
from e2e.scenarios.sub import brake_episodes, brake_flips, governor_of, launch_phase
from e2e.ship import Flight, forward_lever

ARRIVE_BLOCKS = 20.0
PATIENCE = 1.6
EXTRA_S = 60.0
MAX_STOPS = 2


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


def sail_to_airlock(ctx: Context, name: str):
    """Boots, launches and drives the named route until the ship is within ARRIVE_BLOCKS of the first airlock.
    Returns the flight, the airlock's x and z and the route-check report, or None when the preflight refuses the route."""
    world = ctx.boot()
    airlock = airlock_mod.stored(world.server)[0::2]
    spec = route.to_airlock(route.parse_route(name), airlock)
    consts = helmsim.load_constants()
    field, failed, _ = pregen.pregenerated_floor(route.route_bounds(spec), ctx.options.java, ctx.options.seed)
    ctx.check("the corridor generated without chunk errors", not failed, pregen.describe(failed))
    report = route.check_route(field, spec, "follow", consts)
    print(report.line, flush=True)
    ctx.check("route-check preflight: the floor allows the route to this seed's airlock", report.ok, report.line)
    if not report.ok:
        return None
    flight = ctx.start_flight(world)
    launch_phase(ctx, flight)
    waypoints = helmsman.Waypoints([*(tuple(p) for p in spec.points[1:-1]), airlock])
    flight.set_lever("FOLLOW", True)
    flight.set_lever("GOVERNOR", True)
    flight.set_lever(forward_lever(), True)
    limit = report.sim.eta_s * PATIENCE + EXTRA_S
    flight.run(limit, on_sample=steer(flight, waypoints),
               until=lambda s: waypoints.arrived((s["pos"][0], s["pos"][2]), ARRIVE_BLOCKS))
    return flight, airlock, report


def voyage(ctx: Context, name: str) -> None:
    sailed = sail_to_airlock(ctx, name)
    if sailed is None:
        return
    flight, airlock, report = sailed
    here = (flight.last["pos"][0], flight.last["pos"][2])
    gap = ((here[0] - airlock[0]) ** 2 + (here[1] - airlock[1]) ** 2) ** 0.5
    ctx.check(f"the ship arrives within {ARRIVE_BLOCKS:g} blocks of the first airlock", gap <= ARRIVE_BLOCKS,
              f"{gap:.0f} blocks from {airlock} after {(flight.last['tick'] - flight.samples[0]['tick']) / 20:.0f} s")
    known = [s["oracle"]["clearance"] for s in flight.after_launch_phase() if s.get("oracle", {}).get("known")]
    ctx.check("the oracle's minimum clearance is at least 2", bool(known) and min(known) >= 2.0,
              f"minimum {min(known, default=float('nan')):.2f}")
    report_governor(ctx, flight.after_launch_phase(), report)
    ctx.terrain_budget(flight, allow=("TERRAIN_GOVERNED",))


def report_governor(ctx: Context, flown: list[dict], preflight) -> None:
    """How the governor behaved on the way, counted from the samples and set beside the simulator's figures."""
    states = [governor_of(s).get("State") for s in flown]
    changes = sum(a != b for a, b in zip(states, states[1:], strict=False))
    counts = {state: states.count(state) for state in ("CLEAR", "LIMIT", "BRAKE", "OFF")}
    steps = sorted({governor_of(s).get("Limit") for s in flown if governor_of(s).get("Limit") is not None})
    stops = brake_episodes(flown)
    print(f"governor: {changes} state changes, {stops} stops, {brake_flips(flown)} BRAKE flips; samples "
          f"{counts['CLEAR']} clear, {counts['LIMIT']} limited, {counts['BRAKE']} braked (route-check expected braked "
          f"{preflight.sim.braked_s:.0f} s, limited {preflight.sim.limited_s:.0f} s); steps seen {steps}", flush=True)
    ctx.note(governor_state_changes=changes, governor_stops=stops, governor_brake_flips=brake_flips(flown), governor_samples=counts)
    ctx.check(f"the governor stops at most {MAX_STOPS} times on the way", stops <= MAX_STOPS, f"{stops} stops, {changes} state changes")


@scenario("ch1.voyage_south", "FOLLOW with the forward lever latched and a heading keeper, round the ridge to the airlock",
          requires=("helm_set",), moving=True, minutes=4)
def voyage_south(ctx: Context) -> None:
    voyage(ctx, "south")


@scenario("ch1.voyage_straight", "the same, straight over the ridge", requires=("helm_set",), moving=True, minutes=3.5)
def voyage_straight(ctx: Context) -> None:
    voyage(ctx, "straight")
