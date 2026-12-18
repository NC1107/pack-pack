"""Docking the start sub at a dome's airlock with the helm's DOCK key, headless.

A server run holds no real player, so the passage through the side door is a client check (docs: visual_checks); this
drives the ship to the airlock, turns her beam-on, docks her and reads what the physics did. The same run is made at the
first dome of the benchmark seed (`--seed S` makes it at another seed's) and at the second dome of the benchmark seed,
which has other terrain around the airlock.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace

from e2e import airlock as airlock_mod
from e2e import helmsman
from e2e.scenarios import scenario
from e2e.scenarios.context import Context
from e2e.scenarios.sub import launch_phase
from e2e.scenarios.voyage import sail_to_airlock, steer
from e2e.ship import forward_lever

BEAM_ON_TOLERANCE_DEG = 6.0
TURN_LIMIT_S = 60.0
DOCK_LIMIT_S = 90.0
HOLD_TICKS = 600
HOLD_TOLERANCE_M = 0.2
STEP_TICKS = 20
UNDOCK_MOVE_M = 0.3
UNDOCK_TICKS = 200
# The domes lie on a grid of this many blocks (tools/world_layers.py DOME_GRID); the second dome of the first row is one step east.
DOME_GRID_BLOCKS = 1024
STANDOFF_BLOCKS = 15.0
VOYAGE_LIMIT_S = 900.0
ARRIVE_BLOCKS = 12.0
# A box of stone this far out from the door and this far to the side and above and below it leaves no berth.
WALL_OUT, WALL_SIDE, WALL_BELOW, WALL_ABOVE = 16, 16, 6, 14
FACINGS = {"west": (-1, 0), "east": (1, 0), "north": (0, -1), "south": (0, 1)}


@dataclass(frozen=True)
class Placement:
    """Where the dock is tried: the world seed (None for the benchmark seed) and which dome's airlock, counting east from the first."""
    seed: str | None
    dome: int = 0
    label: str = "first dome"


def beam_on_heading(out: tuple[int, int]) -> float:
    """The compass heading at which her starboard side door faces an airlock that faces `out`: the bow is turned a quarter
    from the airlock's own direction."""
    return math.degrees(math.atan2(-out[1], -out[0])) % 360.0


def dock_state(flight) -> dict:
    return flight.world.helm_status()["helm_state"]["dock"]


def press_dock(flight) -> None:
    flight.set_lever("DOCK", True)
    flight.advance(4)
    flight.set_lever("DOCK", False)
    flight.advance(4)


def turn_beam_on(flight, heading: float) -> float:
    """Stops her and turns her bow to the heading that lies beam-on to the airlock; returns the heading error left."""
    flight.set_lever("AHEAD", False)
    flight.set_lever("ASTERN", False)
    for _ in range(round(TURN_LIMIT_S * 20 / STEP_TICKS)):
        sample = flight.advance(STEP_TICKS)
        for lever, on in helmsman.keeper_levers(sample["heading"], heading, BEAM_ON_TOLERANCE_DEG).items():
            flight.set_lever(lever, on)
        if abs(helmsman.wrap(heading - sample["heading"])) <= BEAM_ON_TOLERANCE_DEG and sample["hspeed"] < 0.5:
            break
    flight.set_lever("PORT", False)
    flight.set_lever("STBD", False)
    flight.advance(40)
    return abs(helmsman.wrap(heading - flight.last["heading"]))


def wait_for(flight, phase: str, seconds: float, overlaps: list[int] | None = None) -> bool:
    """Advances until the dock reaches the phase; the hull blocks lying in the world at each step are added to `overlaps`."""
    for _ in range(round(seconds * 20 / STEP_TICKS)):
        flight.advance(STEP_TICKS)
        state = dock_state(flight)
        if overlaps is not None and "hull_overlap" in state:
            overlaps.append(state["hull_overlap"]["count"])
            if state["hull_overlap"]["count"] and state["hull_overlap"]["count"] >= max(overlaps):
                print(f"overlap {state['hull_overlap']['count']} at {flight.last['pos']} phase {state['phase']} distance {state['distance']:.1f}: "
                      f"{state['hull_overlap']['kinds']} {state['hull_overlap']['sample']}", flush=True)
        if state["phase"] == phase:
            return True
    print(f"never {phase}: {dock_state(flight)} after {seconds:g} s", flush=True)
    return False


def check_clear_of_the_world(ctx: Context, flight) -> None:
    """Docked, no hull block lies in a block of the world (the basin floor, the glass, the pier), and the berth was planned
    with every hull block a cell clear of anything solid."""
    dock = dock_state(flight)
    print(f"docked at {flight.last['pos']} keel {flight.last['keel_min_y']} plan_contacts {dock.get('plan_contacts')} "
          f"overlap {dock.get('hull_overlap')} touching {dock.get('hull_touching')}", flush=True)
    overlap = dock.get("hull_overlap", {})
    ctx.check("docked, no hull block lies inside a block of the world", overlap.get("count") == 0, str(overlap))
    plants = dock.get("hull_plants", {})
    ctx.check("docked, no plant stands in the cabin or the hull (a click on the side door would hit it)", plants.get("count") == 0, str(plants))
    ctx.check("the berth was planned with no hull block within a cell of the world", dock.get("plan_contacts") == 0, str(dock))


def drift_over(flight, ticks: int) -> float:
    """The most the ship strays from where she was, over this many ticks, from her samples."""
    start = tuple(flight.last["pos"])
    worst = 0.0
    for _ in range(ticks // STEP_TICKS):
        worst = max(worst, math.dist(start, flight.advance(STEP_TICKS)["pos"]))
    return worst


def door_facing(world, door: tuple[int, int, int]) -> tuple[int, int]:
    """The way the airlock door faces, read from the block with its chunk forceloaded; the ship lies on that side."""
    world.server.rcon(f"forceload add {door[0]} {door[2]}", resend=True)
    for _ in range(40):
        for name, step in FACINGS.items():
            reply = world.server.rcon(f"execute if block {door[0]} {door[1]} {door[2]} {airlock_mod.DOME_AIRLOCK}[facing={name}]", resend=True)
            if "passed" in reply:
                return step
        world.clock.advance(20)
    raise RuntimeError(f"no airlock door block at {door} after waiting for its chunk")


def door_of_dome(world, dome: int) -> tuple[int, int, int]:
    first = airlock_mod.stored(world.server)
    reply = world.server.rcon(f"packpack start airlock {first[0] + dome * DOME_GRID_BLOCKS} {first[2]}", resend=True)
    cell = airlock_mod.parse_cell(reply)
    if cell is None:
        raise RuntimeError(f"no dome with an airlock near dome {dome}: {reply!r}")
    return cell


def fly_to(flight, point: tuple[float, float], limit_s: float) -> bool:
    """FOLLOW the floor with the forward lever latched and steer to the point; True when she is within ARRIVE_BLOCKS of it."""
    waypoints = helmsman.Waypoints([point])
    flight.set_lever("FOLLOW", True)
    flight.set_lever("GOVERNOR", True)
    flight.set_lever(forward_lever(), True)
    flight.run(limit_s, on_sample=steer(flight, waypoints), until=lambda s: waypoints.arrived((s["pos"][0], s["pos"][2]), ARRIVE_BLOCKS))
    return waypoints.arrived((flight.last["pos"][0], flight.last["pos"][2]), ARRIVE_BLOCKS)


def sail_to_dome(ctx: Context, dome: int):
    """Boots, launches and sails her east along z 0, north of the first dome, and then south to the standoff in front
    of the door of a dome further along the row. Returns the flight, the door and the way it faces, or None."""
    world = ctx.boot()
    door = door_of_dome(world, dome)
    out = door_facing(world, door)
    ctx.check("the airlock of a dome in the first row faces west, toward the origin", out == (-1, 0), f"{door} faces {out}")
    flight = ctx.start_flight(world)
    launch_phase(ctx, flight)
    standoff = (door[0] + out[0] * STANDOFF_BLOCKS, door[2] + out[1] * STANDOFF_BLOCKS)
    for waypoint in ((standoff[0], 0.0), standoff):
        if not fly_to(flight, waypoint, VOYAGE_LIMIT_S):
            ctx.check(f"the ship sails to {waypoint}", False, f"at {flight.last['pos']}")
            return None
    ctx.check(f"the ship sails to the standoff in front of the door at {door}", True, f"at {flight.last['pos']}")
    return flight, door, out


def wall_cells(door: tuple[int, int, int], out: tuple[int, int]) -> tuple[tuple[int, int, int], tuple[int, int, int]]:
    """The two corners of a box in front of the door that no berth's hull can avoid."""
    side = (-out[1], out[0])
    a = (door[0] + side[0] * WALL_SIDE, door[1] - WALL_BELOW, door[2] + side[1] * WALL_SIDE)
    b = (door[0] + out[0] * WALL_OUT - side[0] * WALL_SIDE, door[1] + WALL_ABOVE, door[2] + out[1] * WALL_OUT - side[1] * WALL_SIDE)
    return a, b


def check_no_berth(ctx: Context, flight, door: tuple[int, int, int], out: tuple[int, int]) -> None:
    """With stone in front of the door every berth is blocked: DOCK must not take hold, and the readout says so."""
    server = flight.world.server
    a, b = wall_cells(door, out)
    box = f"{a[0]} {a[1]} {a[2]} {b[0]} {b[1]} {b[2]}"
    server.rcon(f"fill {box} minecraft:stone replace minecraft:water", resend=True)
    flight.advance(20)
    press_dock(flight)
    flight.advance(40)
    state = dock_state(flight)
    readout = server.rcon("packpack helm readout", resend=True)
    print(f"no berth: {state} readout {readout!r}", flush=True)
    ctx.check("with every berth blocked, DOCK finds no berth and the helm does not take hold", state["phase"] == "no_berth" and state["on"],
              str(state))
    ctx.check("the readout says 'No clear berth'", "No clear berth" in readout, readout)
    press_dock(flight)
    ctx.check("DOCK off again", not dock_state(flight)["on"], str(dock_state(flight)))
    server.rcon(f"fill {box} minecraft:water replace minecraft:stone", resend=True)
    # Sable kept colliding with the stone it had seen close under her after the fill took it away again (2026-12-18,
    # with the door raised on its pier she waits a few blocks over the box): she struck it easing in, rolled onto
    # her side and lay on the sea floor. A reload builds its view of the world again from the saved chunks.
    flight.reload()
    flight.advance(20)


def dock_at(ctx: Context, placement: Placement, no_berth_check: bool = False) -> None:
    ctx.options = replace(ctx.options, seed=ctx.options.seed or placement.seed)
    if placement.dome == 0:
        sailed = sail_to_airlock(ctx, "south")
        if sailed is None:
            return
        flight, airlock, _ = sailed
        door = airlock_mod.stored(flight.world.server)
        out = door_facing(flight.world, door)
    else:
        sailed = sail_to_dome(ctx, placement.dome)
        if sailed is None:
            return
        flight, door, out = sailed
    error = turn_beam_on(flight, beam_on_heading(out))
    ctx.check("the ship lies beam-on to the airlock (within 10 degrees)", error <= 10.0, f"{error:.0f} degrees off, heading {flight.last['heading']:.0f}")
    state = dock_state(flight)
    ctx.check("within the capture range the helm reads closing or aligned", state["phase"] in ("closing", "aligned"), str(state))
    print(f"before DOCK: keel {flight.last['keel_min_y']} pos {flight.last['pos']} {dock_state(flight)}", flush=True)
    if no_berth_check:
        check_no_berth(ctx, flight, door, out)
    press_dock(flight)
    ctx.check("DOCK is on", dock_state(flight)["on"], str(dock_state(flight)))
    overlaps: list[int] = []
    locked = wait_for(flight, "locked", DOCK_LIMIT_S, overlaps)
    ctx.check("easing in, no hull block lies in the glass, the pier or the floor", bool(overlaps) and max(overlaps) == 0,
              f"{len(overlaps)} samples, worst {max(overlaps, default=-1)}")
    ctx.check(f"the helm eases her in and locks her within {DOCK_LIMIT_S:g} s", locked, str(dock_state(flight)))
    if not locked:
        return
    ctx.check("locked, the side door lies within 0.2 m of its berth", 0 <= dock_state(flight)["distance"] <= 0.2, str(dock_state(flight)))
    locked_distance = dock_state(flight)["distance"]
    flight.advance(100)
    check_clear_of_the_world(ctx, flight)
    worst = drift_over(flight, HOLD_TICKS)
    ctx.check(f"she holds within {HOLD_TOLERANCE_M} m for {HOLD_TICKS} ticks", worst <= HOLD_TOLERANCE_M,
              f"strayed {worst:.3f} m, side door {dock_state(flight)['distance']:.3f} m from its berth, heading {flight.last['heading']:.2f}")
    report_line(placement, ctx.options.seed, door, flight, locked_distance, worst, max(overlaps))
    flight.reload()
    ctx.check("after a reload the helm still holds her at the berth", wait_for(flight, "locked", 30.0), str(dock_state(flight)))
    flight.advance(100)
    worst = drift_over(flight, HOLD_TICKS // 2)
    ctx.check(f"and she holds within {HOLD_TOLERANCE_M} m", worst <= HOLD_TOLERANCE_M, f"strayed {worst:.3f} m")
    before = tuple(flight.last["pos"])
    press_dock(flight)
    ctx.check("DOCK off lets go", dock_state(flight)["phase"] != "locked" and not dock_state(flight)["on"], str(dock_state(flight)))
    flight.advance(UNDOCK_TICKS)
    moved = math.dist(before, flight.last["pos"])
    ctx.check(f"released, she moves again (more than {UNDOCK_MOVE_M} m in {UNDOCK_TICKS} ticks)", moved > UNDOCK_MOVE_M, f"moved {moved:.2f} m")
    ctx.finish_flights()


def report_line(placement: Placement, seed: str | None, door: tuple[int, int, int], flight, locked_distance: float, drift: float, worst_overlap: int) -> None:
    """One line a person can read the run's numbers from (and a table can be made of)."""
    dock = dock_state(flight)
    print(f"DOCKED {placement.label} seed {seed or 'benchmark'} door {door}: plan gap {dock.get('plan_gap')} lift {dock.get('plan_lift')} "
          f"contacts {dock.get('plan_contacts')}, standoff {STANDOFF_BLOCKS:g} m, easing overlap worst {worst_overlap}, docked overlap "
          f"{dock.get('hull_overlap', {}).get('count')} touching {dock.get('hull_touching', {}).get('count')}, locked {locked_distance:.2f} m, "
          f"hold drift {drift:.3f} m", flush=True)


@scenario("ch1.dock", "turned beam-on within 35 m of the first airlock, a wall of stone in front of it leaves no berth and DOCK says so, then DOCK eases her in "
          "and locks her: she holds for 600 ticks, holds across a reload, and lets go on DOCK off", requires=("helm_set",), moving=True, minutes=5)
def dock(ctx: Context) -> None:
    dock_at(ctx, Placement(None), no_berth_check=True)


@scenario("ch1.dock_second_dome", "the same dock at the second dome of the benchmark seed, sailed to along z 0 and then south",
          requires=("helm_set",), moving=True, minutes=5)
def dock_second_dome(ctx: Context) -> None:
    dock_at(ctx, Placement(None, 1, "second dome"))
