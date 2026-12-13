"""Docking the start sub at the first dome's airlock with the helm's DOCK key, headless.

A server run holds no real player, so the passage through the side door is a client check (docs: visual_checks); this
drives the ship to the airlock, turns her beam-on, docks her and reads what the physics did.
"""

from __future__ import annotations

import math

from e2e import helmsman
from e2e.scenarios import scenario
from e2e.scenarios.context import Context
from e2e.scenarios.voyage import sail_to_airlock

# The first dome's airlock faces west (the dome lies east of the origin), so the bow points north when she lies beam-on to it.
BEAM_ON_HEADING = 0.0
TURN_LIMIT_S = 60.0
DOCK_LIMIT_S = 90.0
HOLD_TICKS = 600
HOLD_TOLERANCE_M = 0.2
STEP_TICKS = 20
UNDOCK_MOVE_M = 0.3
UNDOCK_TICKS = 200


def dock_state(flight) -> dict:
    return flight.world.helm_status()["helm_state"]["dock"]


def press_dock(flight) -> None:
    flight.set_lever("DOCK", True)
    flight.advance(4)
    flight.set_lever("DOCK", False)
    flight.advance(4)


def turn_beam_on(flight) -> float:
    """Stops her and turns her bow to the heading that lies beam-on to the airlock; returns the heading error left."""
    flight.set_lever("AHEAD", False)
    flight.set_lever("ASTERN", False)
    for _ in range(round(TURN_LIMIT_S * 20 / STEP_TICKS)):
        sample = flight.advance(STEP_TICKS)
        for lever, on in helmsman.keeper_levers(sample["heading"], BEAM_ON_HEADING, 6.0).items():
            flight.set_lever(lever, on)
        if abs(helmsman.wrap(BEAM_ON_HEADING - sample["heading"])) <= 6.0 and sample["hspeed"] < 0.5:
            break
    flight.set_lever("PORT", False)
    flight.set_lever("STBD", False)
    flight.advance(40)
    return abs(helmsman.wrap(BEAM_ON_HEADING - flight.last["heading"]))


def wait_for(flight, phase: str, seconds: float) -> bool:
    for _ in range(round(seconds * 20 / STEP_TICKS)):
        flight.advance(STEP_TICKS)
        if dock_state(flight)["phase"] == phase:
            return True
    return False


def drift_over(flight, ticks: int) -> float:
    """The most the ship strays from where she was, over this many ticks, from her samples."""
    start = tuple(flight.last["pos"])
    worst = 0.0
    for _ in range(ticks // STEP_TICKS):
        worst = max(worst, math.dist(start, flight.advance(STEP_TICKS)["pos"]))
    return worst


@scenario("ch1.dock", "turned beam-on within 25 m of the first airlock, DOCK eases her in and locks her: she holds for 600 ticks, "
          "holds across a reload, and lets go on DOCK off", requires=("helm_set",), moving=True)
def dock(ctx: Context) -> None:
    sailed = sail_to_airlock(ctx, "south")
    if sailed is None:
        return
    flight, airlock, _ = sailed
    error = turn_beam_on(flight)
    ctx.check("the ship lies beam-on to the airlock (within 10 degrees)", error <= 10.0, f"{error:.0f} degrees off, heading {flight.last['heading']:.0f}")
    state = dock_state(flight)
    ctx.check("within the capture range the helm reads closing or aligned", state["phase"] in ("closing", "aligned"), str(state))
    press_dock(flight)
    ctx.check("DOCK is on", dock_state(flight)["on"], str(dock_state(flight)))
    locked = wait_for(flight, "locked", DOCK_LIMIT_S)
    ctx.check(f"the helm eases her in and locks her within {DOCK_LIMIT_S:g} s", locked, str(dock_state(flight)))
    if not locked:
        return
    ctx.check("locked, the side door lies within 0.5 m of its berth", 0 <= dock_state(flight)["distance"] <= 0.5, str(dock_state(flight)))
    flight.advance(100)
    worst = drift_over(flight, HOLD_TICKS)
    ctx.check(f"she holds within {HOLD_TOLERANCE_M} m for {HOLD_TICKS} ticks", worst <= HOLD_TOLERANCE_M, f"strayed {worst:.3f} m")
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
