"""Guarded hull cutting: at the start's depth a survival player cannot cut a plate with the sea behind it (that opens the
cabin and Deep Seas implodes her within seconds), can break the cabin's furniture, and can grow the sub the safe way:
plate in the outside of the new room first, then cut through into it."""

from __future__ import annotations

import re

import start_sub
from e2e.scenarios import scenario
from e2e.scenarios.context import Context
from e2e.scenarios.sub import HOVER_S, HULL_LIMIT_MIN, launch_phase
from e2e.ship import Flight, World, xyz

PLATE = start_sub.HULL
# A side plate of the cabin on the starboard quarter and the open water beyond it, where the new room goes.
SIDE_PLATE = (4, 6, -5)
NEW_ROOM = (4, 6, -6)
FURNITURE = (-2, 4, -3)
RUG = "farmersdelight:canvas_rug"
# Deep Seas dooms a sub with an open cabin at this depth within about 6 s; twice that shows the refusal kept her whole.
WATCH_S = 12.0
# Deep Seas rescans the compartments a moment after the hull changes; the investigation saw the new room sealed in 3 s.
RESCAN_S = 3.0
SAFE_DEPTH_M = 7
REFUSED = re.compile(r"Hull cut refused: ship \S+ cell (-?\d+), (-?\d+), (-?\d+) FLOODS at (\d+) m")


def deep_seas(flight: Flight) -> dict:
    return flight.sample().get("deep_seas") or {}


def brief(state: dict) -> dict:
    return {key: state.get(key) for key in ("cabin_sealed", "cabin_internal", "hull_limit", "cracks", "breached", "doomed")}


def whole(state: dict) -> bool:
    """Sealed, rated for the start's depth and not on her way down."""
    return bool(state.get("cabin_sealed")) and (state.get("hull_limit") or 0) >= HULL_LIMIT_MIN \
        and not state.get("doomed") and not state.get("breached")


def is_block(world: World, flight: Flight, cell: tuple[int, int, int], block: str) -> bool:
    reply = world.server.rcon(f"execute if block {xyz(flight.plot.cell(cell))} {block}", resend=True)
    return "passed" in reply.lower()


def cut(world: World, flight: Flight, cell: tuple[int, int, int]) -> str:
    """Break a block as a survival player does; the reply says whether it went and what is there now."""
    return world.server.rcon(f"packpack probe break {xyz(flight.plot.cell(cell))}", resend=False).strip()


def watch(ctx: Context, flight: Flight, label: str) -> dict:
    flight.run(WATCH_S)
    state = deep_seas(flight)
    ctx.note(**{label: brief(state)})
    return state


@scenario("sub.hull_cut", "at the start's depth a survival player's cut through a plate with the sea behind it is refused "
          "and she stays whole, the cabin's furniture breaks, and plating the outside of a new room first then cutting "
          "through grows the cabin", moving=True, minutes=2.5)
def hull_cut(ctx: Context) -> None:
    design = start_sub.blocks()
    if not design.get(SIDE_PLATE, "").startswith(PLATE) or NEW_ROOM in design or design.get(FURNITURE) != RUG:
        raise AssertionError(f"the start sub no longer has a plate at {SIDE_PLATE} with water at {NEW_ROOM} and a rug at {FURNITURE}")
    world = ctx.boot()
    flight = ctx.start_flight(world)
    launch_phase(ctx, flight)
    flight.run(HOVER_S / 2)
    before = deep_seas(flight)
    ctx.note(hover=brief(before))
    ctx.check("she hovers whole at the start's depth before any cut", whole(before), str(brief(before)))

    reply = cut(world, flight, FURNITURE)
    ctx.check("a survival player breaks the cabin's rug", reply.startswith("break true") and not is_block(world, flight, FURNITURE, RUG),
              reply)
    after_rug = watch(ctx, flight, "after_rug")
    ctx.check("she stays whole after the rug goes", whole(after_rug), str(brief(after_rug)))

    mark = world.server.mark()
    reply = cut(world, flight, SIDE_PLATE)
    ctx.check("cutting the side plate with the sea behind it is refused", reply.startswith("break false")
              and is_block(world, flight, SIDE_PLATE, PLATE), reply)
    refused = [m for m in map(REFUSED.search, world.server.log_since(mark).splitlines()) if m]
    ctx.note(refused=[m.group(0) for m in refused])
    ctx.check(f"the refusal is for flooding the cabin deeper than {SAFE_DEPTH_M} m", bool(refused)
              and int(refused[0].group(4)) > SAFE_DEPTH_M, "; ".join(m.group(0) for m in refused) or "nothing logged")
    after_refusal = watch(ctx, flight, "after_refusal")
    ctx.check("she stays whole after the refused cut", whole(after_refusal), str(brief(after_refusal)))

    x, y, z = NEW_ROOM
    shell = [c for c in ((x + 1, y, z), (x - 1, y, z), (x, y + 1, z), (x, y - 1, z), (x, y, z - 1)) if c not in design]
    for cell in shell:
        world.server.rcon(f"setblock {xyz(flight.plot.cell(cell))} {PLATE}", resend=True)
    flight.run(RESCAN_S)
    enclosed = deep_seas(flight)
    ctx.note(new_room_shell=shell, enclosed=brief(enclosed))
    reply = cut(world, flight, SIDE_PLATE)
    ctx.check("with the new room plated in, the side plate cuts", reply.startswith("break true")
              and not is_block(world, flight, SIDE_PLATE, PLATE), reply)
    grown = watch(ctx, flight, "grown")
    ctx.check("the cabin grows into the new room and stays whole", whole(grown)
              and (grown.get("cabin_internal") or 0) > (enclosed.get("cabin_internal") or 0),
              f"{brief(enclosed)} -> {brief(grown)}")
