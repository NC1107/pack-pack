"""A ravine and its vent chamber seen with a real client: from the rim, from the middle of the wall, and from the chamber.

The player is in creative mode, so the pressure takes no hold of them at the depths a diver cannot stand, and has no
effects, so the water is as dark as it is for a player without night vision. Frames are taken at noon and at midnight
(the sea floor is dark at both, which is the point), from the plain at the ravine's edge, from the water in the ravine, and
from the chamber's floor.
"""

from __future__ import annotations

import math
import time

import vent_sites
import world_layers
from e2e import client_tier, pregen
from e2e.client_tier import PLAYER, Options, Tier
from e2e.hatch_climb import ProbeOptions
from e2e.result import Run

NOON, MIDNIGHT = 6000, 18000
SETTLE_S = 4.0
RIM_STANDOFF = 3
EYE_ABOVE_PLAIN = 7
FIRST_FRAME_S = 12.0
SEARCH_FROM = 60
CHAMBER_REACH = 130


def yaw_to(frm: tuple[float, float], to: tuple[float, float]) -> float:
    """Minecraft's yaw for a view from one place toward another: 0 looks south (+z), 90 looks west (-x)."""
    return math.degrees(math.atan2(-(to[0] - frm[0]), to[1] - frm[1]))


def floor_under(tier: Tier, x: int, z: int, top: int = SEARCH_FROM, bottom: int = world_layers.VENT_FLOOR_Y - 4) -> int | None:
    """The y of the first water block over the floor in a column, read off the server."""
    tier.rcon(f"forceload add {x} {z}", resend=True)
    time.sleep(2.0)
    for y in range(top, bottom, -1):
        reply = tier.rcon(f"execute if block {x} {y} {z} minecraft:water", resend=True)
        if "passed" in reply:
            below = tier.rcon(f"execute if block {x} {y - 1} {z} minecraft:water", resend=True)
            if "failed" in below:
                return y
    return None


def rim_view(path: list[tuple[float, float]], at: int) -> tuple[tuple[float, float], tuple[float, float], float]:
    """A point just outside the ravine's rim to its east or west, the centre line point it faces, and the yaw there."""
    here, ahead = path[at], path[at + 1]
    length = math.hypot(ahead[0] - here[0], ahead[1] - here[1])
    nx, nz = -(ahead[1] - here[1]) / length, (ahead[0] - here[0]) / length
    off = 0
    while world_layers.ravine_edge_distance(here[0] + nx * off, here[1] + nz * off) < RIM_STANDOFF:
        off += 1
    stand = (here[0] + nx * off, here[1] + nz * off)
    return stand, here, yaw_to(stand, here)


def snap(tier: Tier, name: str, position: tuple[float, float, float], yaw: float, pitch: float) -> None:
    tier.rcon(f"tp {PLAYER} {position[0] + 0.5} {position[1]} {position[2] + 0.5} {yaw} {pitch}")
    time.sleep(SETTLE_S)
    tier.look(yaw, pitch)
    tier.snapshot(name)


def at_both_times(tier: Tier, name: str, position: tuple[float, float, float], yaw: float, pitch: float) -> None:
    for label, clock in (("day", NOON), ("night", MIDNIGHT)):
        tier.rcon(f"time set {clock}")
        snap(tier, f"{name}_{label}", position, yaw, pitch)


def execute(tier: Tier) -> None:
    tier.preflight()
    tier.start_display()
    tier.boot_server()
    chamber = vent_sites.site(0, 0)
    source = next(cell for cell in ((0, -1), (-1, 0)) if world_layers.ravine_target(*cell) == (0, 0))
    path = world_layers.ravine_path(*source, steps=100)
    mid = next(i for i, p in enumerate(path) if p[1] >= 20)
    bounds = (int(min(chamber[0], path[mid][0])) - CHAMBER_REACH, int(path[mid][1]) - CHAMBER_REACH,
              int(max(chamber[0], path[mid][0])) + CHAMBER_REACH, chamber[1] + CHAMBER_REACH)
    failed = pregen.generate_on(tier.server, bounds)
    tier.run.check("the ravine and its chamber generated without chunk errors", not failed, pregen.describe(failed) or "0 failed")
    tier.start_client()
    tier.check_join()
    assert tier.game
    tier.rcon(f"gamemode creative {PLAYER}")
    tier.rcon(f"effect clear {PLAYER}")
    tier.game.focus()

    stand, centre, yaw = rim_view(path, mid)
    rim_y = floor_under(tier, round(stand[0]), round(stand[1]))
    tier.run.check(f"the plain at the ravine's rim {tuple(round(v) for v in stand)} has a floor", rim_y is not None, f"floor {rim_y}")
    if rim_y is None:
        return
    time.sleep(FIRST_FRAME_S)
    stand_at = (stand[0], rim_y + EYE_ABOVE_PLAIN, stand[1])
    at_both_times(tier, "rim_looking_down", stand_at, yaw, 40.0)
    along = yaw_to(path[mid], path[mid + 4])
    at_both_times(tier, "rim_looking_along", stand_at, along, 20.0)
    for depth, pitch in ((-110, 55.0), (-110, 0.0)):
        snap(tier, f"in_the_ravine_{abs(depth)}_pitch{int(pitch)}", (centre[0], depth, centre[1]), along, pitch)
    snap(tier, "in_the_ravine_wall", (centre[0], -150, centre[1]), yaw + 90.0, 0.0)
    snap(tier, "looking_up_from_the_ravine", (centre[0], vent_sites.FLOOR_Y + 3, centre[1]), along, -80.0)

    floor = floor_under(tier, chamber[0] + 30, chamber[1], top=vent_sites.FLOOR_Y + 20)
    tier.run.check("the chamber's floor is at the vent depth", floor == vent_sites.FLOOR_Y, f"floor {floor}")
    snap(tier, "chamber_looking_at_the_field", (chamber[0] + 34, vent_sites.FLOOR_Y, chamber[1]), yaw_to((chamber[0] + 34, chamber[1]), chamber), 4.0)
    snap(tier, "chamber_from_above", (chamber[0] + 30, vent_sites.FLOOR_Y + 40, chamber[1]), yaw_to((chamber[0] + 30, chamber[1]), chamber), 40.0)
    snap(tier, "chamber_looking_up", (chamber[0], vent_sites.FLOOR_Y, chamber[1] + 30), 0.0, -75.0)
    snap(tier, "chamber_wall", (chamber[0], vent_sites.FLOOR_Y + 3, chamber[1]), 0.0, 8.0)


def run_probe(options: ProbeOptions) -> str:
    run = Run.start("ravine-look")
    tier = Tier(run, Options(java=options.java, memory=options.memory, keep=options.keep, skip_voyage=True))

    def body() -> str:
        execute(tier)
        return client_tier.finish(tier)

    return client_tier.guarded(tier, body)
