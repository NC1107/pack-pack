"""A ravine and its vent chamber seen with a real client: from the rim, from the middle of the wall, from the chamber, and from
the bridge of the sub as it goes down.

First the player is in creative mode in the diving suit, so the pressure takes no hold of them at the depths a diver cannot
stand, and has no effects, so the water is as dark as it is for a player without night vision. Frames are taken at noon and at
midnight (the sea floor is dark at both, which is the point), from the plain at the ravine's edge, from the water in the
ravine, and from the chamber's floor; the suit must not be sent Deep Seas' "too deep" thought anywhere it is rated for.

Then the player goes back to the start sub, launches it as a player does, and it sails to the ravine and down it with FOLLOW and
GOVERNOR on (the route of the `sub.ravine_descent` scenario); the frames are taken from the seat at the rim, half way down and
settled over the field.
"""

from __future__ import annotations

import math
import time

import vent_sites
import world_layers
from e2e import client_tier, helmsim, helmsman, pregen
from e2e.client_tier import PLAYER, Options, Tier
from e2e.hatch_climb import ProbeOptions
from e2e.result import Run
from e2e.scenarios.ravine import waypoints
from e2e.ship import forward_lever
from e2e.telemetry import parse_json

NOON, MIDNIGHT = 6000, 18000
SETTLE_S = 4.0
RIM_STANDOFF = 12
EYE_ABOVE_PLAIN = 16
FIRST_FRAME_S = 12.0
SEARCH_FROM = 60
CHAMBER_REACH = 130
RIM_SIGHT = 6.0
SAMPLE_EVERY_S = 0.5
SUB_ARRIVE_BLOCKS = 25.0
SUB_PATIENCE = 2.5
SUB_EXTRA_S = 400.0
SUB_SETTLE_S = 15.0
ROUTE_MARGIN = 80
ROUTE_LEGS = 3
SUIT = ("create:copper_diving_helmet", "create_submarine:diving_chestplate", "create_submarine:diving_leggings", "create:copper_diving_boots")
SUIT_SLOTS = ("head", "chest", "legs", "feet")
STEEL_HELMET = "create:copper_diving_helmet[custom_data={packpack_steel_lined:1b}]"
THOUGHT_TAG = "NeoForgeData.PressureThought"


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


def dress(tier: Tier, steel: bool) -> None:
    """The whole copper diving suit, with the steel lining in the helmet when asked, so the camera is rated for where it floats."""
    for item, slot in zip(SUIT, SUIT_SLOTS, strict=True):
        worn = STEEL_HELMET if steel and slot == "head" else item
        tier.rcon(f"item replace entity {PLAYER} armor.{slot} with {worn}")


def route_boxes(points: list[tuple[float, float]]) -> list[tuple[int, int, int, int]]:
    """A box round each long leg of the sub's route, and one round the ravine's winding end of it, since the box of the whole
    route is mostly sea nobody sails."""
    def box(chain: list[tuple[float, float]]) -> tuple[int, int, int, int]:
        return (int(min(p[0] for p in chain)) - ROUTE_MARGIN, int(min(p[1] for p in chain)) - ROUTE_MARGIN,
                int(max(p[0] for p in chain)) + ROUTE_MARGIN, int(max(p[1] for p in chain)) + ROUTE_MARGIN)
    return [box(points[i:i + 2]) for i in range(ROUTE_LEGS)] + [box(points[ROUTE_LEGS:])]


def pregenerate(tier: Tier, camera: tuple[int, int, int, int], points: list[tuple[float, float]], whole_route: bool) -> None:
    failed: list[str] = []
    for box in (camera, *(route_boxes(points) if whole_route else [])):
        failed += pregen.generate_on(tier.server, box)
    tier.run.check("the ravine, its chamber and the way to them generated without chunk errors", not failed, pregen.describe(failed) or "0 failed")


def camera_frames(tier: Tier, path: list[tuple[float, float]], mid: int, chamber: tuple[int, int]) -> None:
    tier.rcon(f"gamemode creative {PLAYER}")
    tier.rcon(f"effect clear {PLAYER}")
    tier.game.focus()
    stand, centre, yaw = rim_view(path, mid)
    rim_y = floor_under(tier, round(stand[0]), round(stand[1]))
    tier.run.check(f"the plain at the ravine's rim {tuple(round(v) for v in stand)} has a floor", rim_y is not None, f"floor {rim_y}")
    if rim_y is None:
        return
    dress(tier, steel=False)
    time.sleep(FIRST_FRAME_S)
    stand_at = (stand[0], rim_y + EYE_ABOVE_PLAIN, stand[1])
    at_both_times(tier, "rim_looking_down", stand_at, yaw, 25.0)
    tier.run.check("the copper suit at the rim, 200 m down and rated for 220, is sent no \"too deep\" thought",
                   "no data" in tier.rcon(f"data get entity {PLAYER} {THOUGHT_TAG}").lower() or "found no elements" in tier.rcon(f"data get entity {PLAYER} {THOUGHT_TAG}").lower(),
                   tier.rcon(f"data get entity {PLAYER} {THOUGHT_TAG}"))
    along = yaw_to(path[mid], path[mid + 4])
    at_both_times(tier, "rim_looking_along", stand_at, along, 20.0)
    dress(tier, steel=True)
    for depth, pitch in ((-110, 55.0), (-110, 0.0)):
        snap(tier, f"in_the_ravine_{abs(depth)}_pitch{int(pitch)}", (centre[0], depth, centre[1]), along, pitch)
    snap(tier, "in_the_ravine_wall", (centre[0], -150, centre[1]), yaw + 90.0, 0.0)
    snap(tier, "looking_up_from_the_ravine", (centre[0], vent_sites.FLOOR_Y + 3, centre[1]), along, -80.0)
    floor = floor_under(tier, chamber[0] + 30, chamber[1], top=vent_sites.FLOOR_Y + 20)
    tier.run.check("the chamber's floor is at the vent depth", floor == vent_sites.FLOOR_Y, f"floor {floor}")
    snap(tier, "chamber_looking_at_the_field", (chamber[0] + 34, vent_sites.FLOOR_Y, chamber[1]), yaw_to((chamber[0] + 34, chamber[1]), chamber), 4.0)
    snap(tier, "chamber_from_above", (chamber[0] + 30, vent_sites.FLOOR_Y + 40, chamber[1]), yaw_to((chamber[0] + 30, chamber[1]), chamber), 40.0)
    snap(tier, "chamber_looking_up", (chamber[0], vent_sites.FLOOR_Y, chamber[1] + 30), 0.0, -75.0)
    snap(tier, "chamber_wall", (chamber[0] - 28, vent_sites.FLOOR_Y + 3, chamber[1]), 90.0, 8.0)
    thought = tier.rcon(f"data get entity {PLAYER} {THOUGHT_TAG}")
    tier.run.check("the steel-lined suit is sent no \"too deep\" thought anywhere in the ravine or the chamber", "no data" in thought.lower() or "found no elements" in thought.lower(), thought)


def view_from_the_seat(tier: Tier, sample: dict, name: str, pitch: float) -> None:
    """A frame from the seat looking along the bow, down by pitch degrees."""
    for _ in range(2):
        tier.look(helmsman.wrap(parse_json(tier.rcon("packpack ship json", resend=True))["heading"] - 180.0), pitch)
    time.sleep(1.0)
    tier.snapshot(name)


def sub_frames(tier: Tier, chamber: tuple[int, int]) -> None:
    """The player boards the start sub, launches it and sails the route of sub.ravine_descent with FOLLOW and GOVERNOR on."""
    tier.rcon(f"gamemode survival {PLAYER}")
    tier.rcon("time set 6000", resend=True)
    sample = tier.launch()
    tier.check_carried(tier.wait_for_liftoff())
    tier.sit()
    assert tier.plot
    points = waypoints()
    route = helmsman.Waypoints(points[1:])
    for lever in ("FOLLOW", "GOVERNOR", forward_lever()):
        tier.rcon(tier.plot.order_command(lever, True), resend=True)
    wanted = {"rim": False, "mid_descent": False}
    mid_y = (world_layers.START_FLOOR_Y + vent_sites.FLOOR_Y) / 2
    held = {"PORT": False, "STBD": False}
    deepest = 1e9
    started = time.monotonic()
    limit = helmsim.Route(tuple(points)).length / helmsim.load_constants().plant.cruise_mps * SUB_PATIENCE + SUB_EXTRA_S
    while time.monotonic() - started < limit:
        sample = parse_json(tier.rcon("packpack ship json", resend=True))
        x, y, z = sample["pos"]
        deepest = min(deepest, y)
        if not wanted["rim"] and world_layers.ravine_edge_distance(x, z) <= RIM_SIGHT:
            wanted["rim"] = True
            view_from_the_seat(tier, sample, "sub_bridge_at_the_rim", 8.0)
        if not wanted["mid_descent"] and y <= mid_y:
            wanted["mid_descent"] = True
            view_from_the_seat(tier, sample, "sub_bridge_mid_descent", 0.0)
        for lever, on in route.steer(sample).items():
            if held[lever] != on:
                tier.rcon(tier.plot.order_command(lever, on), resend=True)
                held[lever] = on
        if route.arrived((x, z), SUB_ARRIVE_BLOCKS):
            break
        time.sleep(SAMPLE_EVERY_S)
    tier.rcon(tier.plot.order_command(forward_lever(), False), resend=True)
    time.sleep(SUB_SETTLE_S)
    sample = parse_json(tier.rcon("packpack ship json", resend=True))
    gap = math.hypot(sample["pos"][0] - chamber[0], sample["pos"][2] - chamber[1])
    tier.run.check(f"the sub arrives within {SUB_ARRIVE_BLOCKS:g} blocks of the vent field", gap <= SUB_ARRIVE_BLOCKS + 5, f"{gap:.0f} blocks away at y {sample['pos'][1]:.0f}")
    tier.run.check("the sub went down the ravine to within a few blocks of the chamber floor", deepest <= vent_sites.FLOOR_Y + 14, f"deepest {deepest:.0f}")
    tier.run.check("the frames at the rim and half way down were taken", all(wanted.values()), str(wanted))
    view_from_the_seat(tier, sample, "sub_bridge_over_the_field", 15.0)


def execute(tier: Tier, frames: str) -> None:
    tier.preflight()
    tier.start_display()
    tier.boot_server()
    chamber = vent_sites.site(0, 0)
    source = next(cell for cell in ((0, -1), (-1, 0)) if world_layers.ravine_target(*cell) == (0, 0))
    path = world_layers.ravine_path(*source, steps=100)
    mid = next(i for i, p in enumerate(path) if p[1] >= 20)
    bounds = (int(min(chamber[0], path[mid][0])) - CHAMBER_REACH, int(path[mid][1]) - CHAMBER_REACH,
              int(max(chamber[0], path[mid][0])) + CHAMBER_REACH, chamber[1] + CHAMBER_REACH)
    pregenerate(tier, bounds, waypoints(), whole_route=frames == "all")
    tier.start_client()
    tier.check_join()
    assert tier.game
    if frames in ("all", "camera"):
        camera_frames(tier, path, mid, chamber)
    if frames in ("all", "sub"):
        sub_frames(tier, chamber)


def run_probe(options: ProbeOptions, frames: str = "all") -> str:
    run = Run.start("ravine-look")
    tier = Tier(run, Options(java=options.java, memory=options.memory, keep=options.keep, skip_voyage=True))

    def body() -> str:
        execute(tier, frames)
        return client_tier.finish(tier)

    return client_tier.guarded(tier, body)
