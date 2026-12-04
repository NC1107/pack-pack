"""The boarding climb, with a real client: a suited player on the sea floor must get back into the sub.

The outer airlock door's sill is four blocks above the floor, higher than the copper boots can jump, so a ladder on a
strut of hull runs up to it. This puts a real client in the starter suit on the floor at the foot of that ladder,
facing the door, holds forward and jump to climb, presses use to open the door, and walks in. The verdict is whether
the server says the player ended inside the airlock room, standing at the deck.
"""

from __future__ import annotations

import time

import start_sub
from e2e import client_tier
from e2e.client_tier import PLAYER, Options, Tier
from e2e.hatch_climb import ProbeOptions
from e2e.result import Run

CLIMB_S = 6.0
WALK_IN_S = 2.0
FACING_NORTH = 180.0
SUIT_SLOTS = ("armor.head", "armor.chest", "armor.legs", "armor.feet")
USE_BUTTON = 3


def suit_up(tier: Tier) -> None:
    for slot, item in zip(SUIT_SLOTS, start_sub.STARTER_KIT, strict=False):
        tier.rcon(f"item replace entity {PLAYER} {slot} with {item}")
    tier.rcon(f"item replace entity {PLAYER} inventory.0 with {start_sub.STARTER_KIT[-1]}")


def board(tier: Tier) -> tuple[float, float, float]:
    assert tier.game
    x, _, z = start_sub.named_blocks()["airlock_outer"]
    fx, fy, fz = tier.cell_world((x, 0, z + 2))
    tier.rcon(f"gamemode survival {PLAYER}")
    suit_up(tier)
    tier.rcon(f"tp {PLAYER} {fx + 0.5} {fy} {fz + 0.5} {FACING_NORTH} 0")
    time.sleep(2.0)
    tier.game.focus()
    for key in ("w", "space"):
        tier.game.key_down(key)
    time.sleep(CLIMB_S)
    tier.game.click(USE_BUTTON)
    tier.game.key_up("space")
    time.sleep(WALK_IN_S)
    tier.game.key_up("w")
    time.sleep(0.5)
    return tier.player_position()


def execute(tier: Tier) -> None:
    tier.preflight()
    tier.start_display()
    spec = tier.preflight_route()
    tier.boot_server()
    tier.pregenerate_route(spec)
    tier.start_client()
    tier.check_join()
    position = board(tier)
    door_x, door_y, door_z = tier.cell_world(start_sub.named_blocks()["airlock_outer"])
    inside = door_x <= position[0] < door_x + 1 and position[2] < door_z + 1 and position[1] >= door_y - 0.01
    tier.run.check("a suited player on the floor climbs the boarding ladder and walks in through the outer door",
                   inside, f"ended at {position}, the outer door is the cell at {(door_x, door_y, door_z)}")


def run_probe(options: ProbeOptions) -> str:
    run = Run.start("boarding-climb")
    tier = Tier(run, Options(java=options.java, memory=options.memory, keep=options.keep, skip_voyage=True))

    def body() -> str:
        execute(tier)
        return client_tier.finish(tier)

    return client_tier.guarded(tier, body)
