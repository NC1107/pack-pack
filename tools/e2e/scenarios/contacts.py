"""Contacts: that the mod and the oracle hear every block of the hull touching the world, not only the relic plating."""

from __future__ import annotations

from e2e import diagnose
from e2e.scenarios import scenario
from e2e.scenarios.context import Context, rebase_contacts
from e2e.scenarios.sub import first_contact, launch_phase
from e2e.ship import reverse_lever

WALL_X = (-34, -32)
WALL_HALF_WIDTH = 24
WALL_Y = (-40, 24)
DRIVE_S = 60
SETTLE_S = 3
RELIC = "packpack_tweaks:"


def build_wall(world) -> None:
    """A stone wall across the stern's path: 3 thick, 49 wide and from below the floor to above the sail."""
    world.server.rcon(f"fill {WALL_X[0]} {WALL_Y[0]} {-WALL_HALF_WIDTH} {WALL_X[1]} {WALL_Y[1]} {WALL_HALF_WIDTH} minecraft:stone",
                      resend=True)


@scenario("sub.wall_contacts", "stern first into a stone wall with the governor off: the contact log hears the screw, "
          "the oracle's 3D check sees the touch", requires=("helm_set",), moving=True)
def wall_contacts(ctx: Context) -> None:
    """The stern carries the screw's nine propellers, which are not relic blocks. Before the contact log heard every
    block the hull wore, a sub backed into a wall reported no contact at all."""
    world = ctx.boot()
    build_wall(world)
    flight = ctx.start_flight(world)
    launch_phase(ctx, flight)
    flight.set_lever("GOVERNOR", False)
    flight.set_lever("FOLLOW", False)
    flight.run(2)
    mark = len(flight.samples)
    flight.set_lever(reverse_lever(), True)
    started = flight.samples[mark - 1]["contacts"]["count"]
    flight.run(DRIVE_S, until=lambda s: s["contacts"]["count"] > started)
    flight.run(SETTLE_S)
    window = flight.samples[mark - 1:]
    rebased = rebase_contacts(window)
    count = rebased[-1]["contacts"]["count"]
    first = next((s["contacts"]["first"] for s in rebased if s["contacts"].get("first")), None)
    ctx.check("the mod's contact log heard the hull touch the wall", count > 0, f"{count} contact(s)")
    ctx.check("the first contact names a ship block that is not relic plating",
              bool(first) and not first.get("block", RELIC).startswith(RELIC), f"first contact {first}")
    ctx.check("the first contact names the stone it hit", bool(first) and first.get("world_block") == "minecraft:stone",
              f"world block {first and first.get('world_block')}")
    where = first_contact(window)
    ctx.check("the first contact is at the wall", where is not None and abs(where[0] - (WALL_X[1] + 1)) <= 2.0,
              f"first contact at {where}, the wall's east face is x {WALL_X[1] + 1}")
    touched = diagnose.touching(window)
    ctx.check("the oracle's own 3D check sees a hull cell touch the wall", bool(touched),
              diagnose.touch_line(touched[0], len(touched)) if touched else "no sample had a touching cell")
    ctx.terrain_budget(flight, window=window, expect=diagnose.TERRAIN_CONTACT)
