"""The way out and back in through the side door, with a real client in the starter suit.

The sub's only way in is one relic pressure door in the starboard side, opening straight into the cabin at deck level.
Suit boots sink and jump about a block, so a ladder under the door brings a diver back up from the sea floor. This
drives a real client both ways with held keys and right-clicks:

1. out: from the deck in front of the door, right-click it open, walk out, and come down the ladder to the sea floor;
2. in: from the sea floor at the foot of the ladder, climb it, right-click the door open when the climb stalls against
   it, walk into the cabin, turn round and shut it.

Frames of the door from the sea and from the cabin come first, and one after each step. The verdicts are the server's:
where the player stands, whether they are in the water, and the door's state.
"""

from __future__ import annotations

import time
from collections.abc import Callable

import start_sub
from e2e import client_tier
from e2e.client_tier import EYE_HEIGHT, PLAYER, Options, Tier, yaw_pitch
from e2e.hatch_climb import ProbeOptions
from e2e.result import Run

FACING_SOUTH = 0.0
FACING_NORTH = 180.0
SUIT_SLOTS = ("armor.head", "armor.chest", "armor.legs", "armor.feet")
USE_BUTTON = 3
POLL_S = 0.1
STALL_S = 0.8
MOVE_TIMEOUT_S = 30.0
DOOR_TRIES = 3
SETTLE_S = 4.0
LAND_POLL_S = 0.25
LAND_TIMEOUT_S = 3.0
# Spectator frames, relative to the build: from the sea off the door, and from the cabin looking at it.
OUTSIDE_FEET = (2.5, 3.0, 11.5)
INSIDE_FEET = (2.5, 4.0, 1.5)


def suit_up(tier: Tier) -> None:
    for slot, item in zip(SUIT_SLOTS, start_sub.STARTER_KIT, strict=False):
        tier.rcon(f"item replace entity {PLAYER} {slot} with {item}")
    tier.rcon(f"item replace entity {PLAYER} inventory.0 with {start_sub.STARTER_KIT[-1]}")


def rel(tier: Tier, position: tuple[float, float, float]) -> tuple[float, float, float]:
    """A world position relative to the build origin, so it reads against start_sub's cells."""
    origin = tier.cell_world((0, 0, 0))
    return position[0] - origin[0], position[1] - origin[1], position[2] - origin[2]


def door_open(tier: Tier) -> bool:
    x, y, z = tier.cell_world(start_sub.door_cells()[0])
    return "passed" in tier.rcon(f"execute if block {x} {y} {z} {start_sub.RELIC_DOOR}[open=true]", resend=True)


def in_water(tier: Tier) -> bool:
    x, y, z = tier.player_position()
    return "passed" in tier.rcon(f"execute if block {x:.2f} {y + EYE_HEIGHT:.2f} {z:.2f} minecraft:water", resend=True)


def click_until(tier: Tier, opened: bool) -> bool:
    """Right-click the door until the server says it is in the state wanted."""
    assert tier.game
    for _ in range(DOOR_TRIES):
        if door_open(tier) == opened:
            return True
        tier.game.click(USE_BUTTON)
        time.sleep(0.5)
    return door_open(tier) == opened


# Vanilla DoorBlock's shapes, named as it names them, as (x0, z0, x1, z1) in sixteenths of the cell, and which one an
# open door of each facing and hinge takes (a shut door takes the one of its facing).
LEAF = {"north": (0, 13, 16, 16), "south": (0, 0, 16, 3), "west": (13, 0, 16, 16), "east": (0, 0, 3, 16)}
OPEN_LEAF = {("south", "right"): "east", ("south", "left"): "west", ("west", "right"): "south",
             ("west", "left"): "north", ("north", "right"): "west", ("north", "left"): "east",
             ("east", "right"): "north", ("east", "left"): "south"}


def leaf_centre(facing: str, hinge: str, opened: bool) -> tuple[float, float]:
    """The middle of the door leaf across its cell (x, z), shut or swung open."""
    x0, z0, x1, z1 = LEAF[OPEN_LEAF[(facing, hinge)] if opened else facing]
    return (x0 + x1) / 32, (z0 + z1) / 32


def aim_at_door(tier: Tier) -> None:
    """Aim at the leaf itself: once it has swung open the middle of the doorway is empty air."""
    x, y, z = start_sub.door_cells()[0]
    state = dict(part.split("=") for part in start_sub.DOOR_SHUT.split("[", 1)[1].split(","))
    dx, dz = leaf_centre(state["facing"], state["hinge"], door_open(tier))
    origin = tier.cell_world((0, 0, 0))
    tier.look_at((origin[0] + x + dx, origin[1] + y + 1.0, origin[2] + z + dz))


def hold_until(tier: Tier, keys: tuple[str, ...], done: Callable[[tuple[float, float, float]], bool],
               on_stall: Callable[[tuple[float, float, float]], bool] | None = None) -> tuple[float, float, float]:
    """Hold keys until `done` holds for the player's position (relative to the build), calling `on_stall` when the
    player has stopped moving for a while; it returns False to give up."""
    assert tier.game
    for key in keys:
        tier.game.key_down(key)
    try:
        deadline = time.monotonic() + MOVE_TIMEOUT_S
        last, since = rel(tier, tier.player_position()), time.monotonic()
        while time.monotonic() < deadline:
            here = rel(tier, tier.player_position())
            if done(here):
                return here
            if max(abs(here[i] - last[i]) for i in range(3)) > 0.05:
                last, since = here, time.monotonic()
            elif on_stall and time.monotonic() - since > STALL_S:
                if not on_stall(here):
                    return here
                since = time.monotonic()
            time.sleep(POLL_S)
        return rel(tier, tier.player_position())
    finally:
        for key in reversed(keys):
            tier.game.key_up(key)


def landed(tier: Tier) -> tuple[float, float, float]:
    """Where the player is once they have stopped rising or falling, relative to the build."""
    deadline = time.monotonic() + LAND_TIMEOUT_S
    last = rel(tier, tier.player_position())
    while time.monotonic() < deadline:
        time.sleep(LAND_POLL_S)
        here = rel(tier, tier.player_position())
        if abs(here[1] - last[1]) < 0.005:
            return here
        last = here
    return last


def frame(tier: Tier, name: str, feet: tuple[float, float, float]) -> None:
    """A spectator's frame of the door from `feet`, relative to the build."""
    x, y, z = start_sub.door_cells()[0]
    target = (x + 0.5, y + 1.0, z + 0.5)
    yaw, pitch = yaw_pitch((feet[0], feet[1] + EYE_HEIGHT, feet[2]), target)
    wx, wy, wz = (v + o for v, o in zip(feet, tier.cell_world((0, 0, 0)), strict=True))
    tier.rcon(f"tp {PLAYER} {wx:.2f} {wy:.2f} {wz:.2f} {yaw:.1f} {pitch:.1f}")
    time.sleep(3.0)
    tier.snapshot(name)


def frame_the_door(tier: Tier) -> None:
    tier.rcon(f"gamemode spectator {PLAYER}")
    tier.rcon(f"effect give {PLAYER} minecraft:night_vision infinite 0 true")
    frame(tier, "door-from-the-sea", OUTSIDE_FEET)
    frame(tier, "door-from-the-cabin", INSIDE_FEET)
    tier.rcon(f"effect clear {PLAYER} minecraft:night_vision")


def step_out(tier: Tier) -> tuple[float, float, float]:
    """From the deck in front of the shut door: open it, walk out over the sill and come down the ladder."""
    assert tier.game
    x, y, z = start_sub.door_cells()[0]
    wx, wy, wz = tier.cell_world((x, y, z - 1))
    tier.rcon(f"tp {PLAYER} {wx + 0.5} {wy} {wz + 0.5} {FACING_SOUTH} 0")
    time.sleep(2.0)
    tier.game.focus()
    aim_at_door(tier)
    opened = click_until(tier, True)
    tier.run.check("the side door opens from the cabin with a right-click", opened, "")
    tier.snapshot("door-open-from-the-cabin")
    tier.look(FACING_SOUTH, 20.0)
    hold_until(tier, ("w",), lambda here: here[2] > z + 1.2)
    time.sleep(SETTLE_S)
    return rel(tier, tier.player_position())


def step_in(tier: Tier) -> tuple[float, float, float]:
    """From the sea floor at the foot of the ladder: climb, open the door the climb stalls against, walk in, shut it."""
    assert tier.game
    x, y, z = start_sub.door_cells()[0]
    lx, ly, lz = start_sub.named_blocks()["door_ladder"]
    wx, wy, wz = tier.cell_world((lx, ly, lz + 1))
    tier.rcon(f"tp {PLAYER} {wx + 0.5} {wy} {wz + 0.5} {FACING_NORTH} 0")
    time.sleep(2.0)
    tier.game.focus()
    tier.look(FACING_NORTH, 0.0)

    def open_the_door(here: tuple[float, float, float]) -> bool:
        aim_at_door(tier)
        opened = click_until(tier, True)
        tier.run.check("the side door opens from the ladder with a right-click", opened, f"stalled at {here}")
        tier.look(FACING_NORTH, 0.0)
        return opened

    hold_until(tier, ("w", "space"), lambda here: here[2] < z - 0.2 and here[1] >= y - 0.05, open_the_door)
    # Space is still held on the step in, so the player is caught mid-hop (y about 4.2) until they come down.
    inside = landed(tier)
    tier.run.check("a suited player on the sea floor climbs the ladder and walks in through the door onto the deck",
                   inside[2] < z - 0.2 and abs(inside[1] - y) < 0.05, f"ended at {inside} (relative to the build), the deck is at y {y}")
    hold_until(tier, ("w",), lambda here: here[2] < z - 1.5)
    aim_at_door(tier)
    tier.run.check("the side door shuts from the cabin with a right-click", click_until(tier, False), "")
    time.sleep(SETTLE_S)
    return rel(tier, tier.player_position())


def execute(tier: Tier) -> None:
    tier.preflight()
    tier.start_display()
    spec = tier.preflight_route()
    tier.boot_server()
    tier.pregenerate_route(spec)
    tier.start_client()
    tier.check_join()
    frame_the_door(tier)
    tier.rcon(f"gamemode survival {PLAYER}")
    suit_up(tier)
    lower = start_sub.door_cells()[0]
    out = step_out(tier)
    tier.run.check("out through the door and down the ladder the player stands outside the hull, in the sea",
                   out[2] > lower[2] + 0.5 and out[1] < lower[1] - 1 and in_water(tier),
                   f"ended at {out} (relative to the build), the door at {lower}")
    tier.snapshot("outside-on-the-floor")
    back = step_in(tier)
    tier.run.check("back on the deck with the door shut the player is dry",
                   back[2] < lower[2] - 1 and abs(back[1] - lower[1]) < 0.05 and not in_water(tier) and not door_open(tier),
                   f"ended at {back} (relative to the build)")
    tier.snapshot("back-on-the-deck")
    health = tier.entity("Health")
    tier.run.check("the player lived through it", float(health.rstrip("f") or 0) > 0, f"health {health}")


def run_probe(options: ProbeOptions) -> str:
    run = Run.start("boarding-climb")
    tier = Tier(run, Options(java=options.java, memory=options.memory, keep=options.keep, skip_voyage=True))

    def body() -> str:
        execute(tier)
        return client_tier.finish(tier)

    return client_tier.guarded(tier, body)
