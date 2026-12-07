"""The way out and back in through the sail, with a real client in the starter suit.

The sub's only way in is the sail, like a real sub's conning tower: the ladder from the deck climbs through the lower
hatch into the lock and through the top hatch in the sail's roof. Suit boots sink and jump about a block, so a ladder
down the starboard side and one up the sail bring a diver back from the sea floor. This drives a real client through
both ways with held keys and right-clicks:

1. out: from the deck, climb the sail ladder looking up, right-click each shut hatch the climb stalls under, and come
   out on the roof; then shut the top hatch from outside;
2. in: from the sea floor at the foot of the side ladder, climb it, step across to the sail ladder, climb onto the
   roof, open the top hatch, step into the hole with short taps (it is narrower than the cell, as the open panel
   stands across one edge), and slide down the ladder to the deck.

The verdicts are the server's: where the player stands and what state each hatch is in. The step down to the sea
floor between the two is a teleport, as the walk off the hull is not what is tested.
"""

from __future__ import annotations

import time
from collections.abc import Callable

import start_sub
from e2e import client_tier
from e2e.client_tier import PLAYER, Options, Tier
from e2e.hatch_climb import ProbeOptions
from e2e.milestones import EYE_HEIGHT, yaw_pitch
from e2e.result import Run

FACING_NORTH = 180.0
LOOK_UP = -89.0
SUIT_SLOTS = ("armor.head", "armor.chest", "armor.legs", "armor.feet")
USE_BUTTON = 3
POLL_S = 0.1
STALL_S = 0.8
CLIMB_TIMEOUT_S = 40.0
SLIDE_S = 6.0
HATCH_TRIES = 3
# Where the player's centre fits through the open top hatch, as offsets from the hatch cell's north edge.
HOLE_Z = (0.5, 0.68)
APPROACH_Z = 0.8
NUDGE_TRIES = 40
NUDGE_S = 0.05
NUDGE_SETTLE_S = 0.4
VIEW_FEET = (9.5, 16.0, 7.5)
VIEW_TARGET = (3.5, 12.0, 0.0)


def suit_up(tier: Tier) -> None:
    for slot, item in zip(SUIT_SLOTS, start_sub.STARTER_KIT, strict=False):
        tier.rcon(f"item replace entity {PLAYER} {slot} with {item}")
    tier.rcon(f"item replace entity {PLAYER} inventory.0 with {start_sub.STARTER_KIT[-1]}")


def rel(tier: Tier, position: tuple[float, float, float]) -> tuple[float, float, float]:
    """A world position relative to the build origin, so it reads against start_sub's cells."""
    origin = tier.cell_world((0, 0, 0))
    return position[0] - origin[0], position[1] - origin[1], position[2] - origin[2]


def hatch_open(tier: Tier, name: str) -> bool:
    x, y, z = tier.cell_world(start_sub.named_blocks()[name])
    return "passed" in tier.rcon(f"execute if block {x} {y} {z} {start_sub.RELIC_HATCH}[open=true]", resend=True)


def click_until(tier: Tier, name: str, opened: bool) -> bool:
    """Right-click what the crosshair is on until the server says the hatch is in the state wanted."""
    assert tier.game
    for _ in range(HATCH_TRIES):
        if hatch_open(tier, name) == opened:
            return True
        tier.game.click(USE_BUTTON)
        time.sleep(0.5)
    return hatch_open(tier, name) == opened


def aim_at(tier: Tier, target_rel: tuple[float, float, float]) -> None:
    x, y, z = tier.player_position()
    target = tuple(v + o for v, o in zip(target_rel, tier.cell_world((0, 0, 0)), strict=True))
    yaw, pitch = yaw_pitch((x, y + EYE_HEIGHT, z), target)
    tier.look(yaw, pitch, tolerance=0.5, tries=8)


def hold_until(tier: Tier, keys: tuple[str, ...], done: Callable[[tuple[float, float, float]], bool],
               on_stall: Callable[[tuple[float, float, float]], bool] | None = None) -> tuple[float, float, float]:
    """Hold keys until `done` holds for the player's position (relative to the build), calling `on_stall` when the
    player has not risen for a while; it returns False to give up."""
    assert tier.game
    for key in keys:
        tier.game.key_down(key)
    try:
        deadline = time.monotonic() + CLIMB_TIMEOUT_S
        best, since = -1e9, time.monotonic()
        while time.monotonic() < deadline:
            here = rel(tier, tier.player_position())
            if done(here):
                return here
            if here[1] > best + 0.05:
                best, since = here[1], time.monotonic()
            elif on_stall and time.monotonic() - since > STALL_S:
                if not on_stall(here):
                    return here
                best, since = here[1], time.monotonic()
            time.sleep(POLL_S)
        return rel(tier, tier.player_position())
    finally:
        for key in reversed(keys):
            tier.game.key_up(key)


def climb_out(tier: Tier) -> tuple[float, float, float]:
    """From the deck at the foot of the sail ladder up and out, opening the hatches from below as they stop the climb."""
    lx, ly, lz = start_sub.named_blocks()["ladder"]
    x, y, z = tier.cell_world((lx, ly, lz + 1))
    tier.rcon(f"tp {PLAYER} {x + 0.5} {y} {z + 0.5} {FACING_NORTH} 0")
    time.sleep(2.0)
    assert tier.game
    tier.game.focus()
    tier.look(FACING_NORTH, LOOK_UP)
    roof = start_sub.SAIL["y1"] + 1

    def open_the_one_above(here: tuple[float, float, float]) -> bool:
        name = "lower_hatch" if here[1] < start_sub.LOCK_FLOOR_Y else "top_hatch"
        opened = click_until(tier, name, True)
        tier.run.check(f"the {name.replace('_', ' ')} opens from below with a right-click", opened, f"stalled at {here}")
        return opened

    return hold_until(tier, ("w",), lambda here: here[1] >= roof - 0.05, open_the_one_above)


def shut_from_outside(tier: Tier) -> bool:
    hx, hy, hz = start_sub.named_blocks()["top_hatch"]
    aim_at(tier, (hx + 0.5, hy + 0.95, hz + 0.1))
    return click_until(tier, "top_hatch", False)


def climb_in(tier: Tier) -> tuple[float, float, float]:
    """From the sea floor up the side ladder and the sail ladder onto the roof, through the top hatch and down."""
    assert tier.game
    sx, sy, sz = start_sub.named_blocks()["side_ladder"]
    x, y, z = tier.cell_world((sx, sy, sz + 1))
    tier.rcon(f"tp {PLAYER} {x + 0.5} {y} {z + 0.5} {FACING_NORTH} 0")
    time.sleep(2.0)
    tier.game.focus()
    tier.look(FACING_NORTH, 0.0)
    hx, hy, hz = start_sub.named_blocks()["top_hatch"]
    roof = hy + 1
    on_roof = hold_until(tier, ("w", "space"), lambda here: here[1] >= roof - 0.05)
    tier.run.check("a suited player on the sea floor climbs the side ladder and the sail ladder onto the roof",
                   on_roof[1] >= roof - 0.05, f"ended at {on_roof} (relative to the build), the roof is at y {roof}")
    tier.snapshot("on-the-roof")
    aim_at(tier, (hx + 0.5, roof - 0.01, hz + 0.5))
    opened = click_until(tier, "top_hatch", True)
    tier.run.check("the top hatch opens from outside with a right-click", opened, "")
    tier.look(FACING_NORTH, 30.0)
    hold_until(tier, ("w",), lambda here: here[2] < hz + HOLE_Z[1] + APPROACH_Z or here[1] < roof - 0.3)
    step_into_the_hole(tier, hz, roof)
    time.sleep(SLIDE_S)
    return rel(tier, tier.player_position())


def step_into_the_hole(tier: Tier, hz: int, roof: int) -> None:
    """Tap forward or back until the player drops through the open hatch. The open panel stands across the north
    edge of the hole, so a 0.6-wide player fits only with their centre in a strip about 0.2 wide: a held key walks
    over it between two polls."""
    assert tier.game
    for _ in range(NUDGE_TRIES):
        here = rel(tier, tier.player_position())
        if here[1] < roof - 0.3:
            return
        if hz + HOLE_Z[0] <= here[2] <= hz + HOLE_Z[1]:
            time.sleep(NUDGE_SETTLE_S)
            continue
        key = "w" if here[2] > hz + HOLE_Z[1] else "s"
        tier.game.key_down(key)
        time.sleep(NUDGE_S)
        tier.game.key_up(key)
        time.sleep(NUDGE_SETTLE_S)


def frame_the_top(tier: Tier) -> None:
    """A spectator's frame of the sail from off the starboard bow: the hatch, the lock and the ladders."""
    tier.rcon(f"gamemode spectator {PLAYER}")
    tier.rcon(f"effect give {PLAYER} minecraft:night_vision infinite 0 true")
    x, y, z = (v + o for v, o in zip(VIEW_FEET, tier.cell_world((0, 0, 0)), strict=True))
    yaw, pitch = yaw_pitch((VIEW_FEET[0], VIEW_FEET[1] + EYE_HEIGHT, VIEW_FEET[2]), VIEW_TARGET)
    tier.rcon(f"tp {PLAYER} {x:.2f} {y:.2f} {z:.2f} {yaw:.1f} {pitch:.1f}")
    time.sleep(3.0)
    tier.snapshot("the-sail-top")


def execute(tier: Tier) -> None:
    tier.preflight()
    tier.start_display()
    spec = tier.preflight_route()
    tier.boot_server()
    tier.pregenerate_route(spec)
    tier.start_client()
    tier.check_join()
    tier.rcon(f"gamemode survival {PLAYER}")
    suit_up(tier)
    frame_the_top(tier)
    tier.rcon(f"gamemode survival {PLAYER}")
    out = climb_out(tier)
    roof = start_sub.SAIL["y1"] + 1
    tier.run.check("from the deck the sail ladder climbs through both hatches and out onto the roof",
                   out[1] >= roof - 0.05, f"ended at {out} (relative to the build), the roof is at y {roof}")
    tier.snapshot("out-on-the-roof")
    tier.run.check("the top hatch shuts from outside with a right-click", shut_from_outside(tier), "")
    back = climb_in(tier)
    deck = start_sub.STAND_Y
    lx, _, lz = start_sub.named_blocks()["ladder"]
    tier.run.check("down through the top hatch the ladder lets the player back onto the deck",
                   abs(back[1] - deck) < 0.05 and abs(back[0] - (lx + 0.5)) < 1.0 and abs(back[2] - (lz + 0.5)) < 1.5,
                   f"ended at {back} (relative to the build), the deck is at y {deck}")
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
