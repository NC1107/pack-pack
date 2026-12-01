"""Builders of synthetic telemetry for the engine tests: packpack-ship/1 lines as the mod prints them, with the
blocks the harness adds."""

from __future__ import annotations

import copy

COMPUTER = "create_submarine:command_sub"
HEALTHY_COMPUTER = {"Depth": 190.0, "TargetDepth": 190.0, "Fill": 50, "Pumps": 2, "Status": "OK"}

HEALTHY = {
    "schema": "packpack-ship/1", "tick": 0, "uuid": "ship-1", "name": None, "loaded": True, "forceloaded": True,
    "pos": [100.0, 0.0, 0.0], "quat": [0.0, 0.0, 0.0, 1.0], "heading": 90.0, "yaw": -90.0, "pitch": 0.0, "roll": 0.0,
    "velocity": [3.2, 0.0, 0.0], "velocity_local": [3.2, 0.0, 0.0], "hspeed": 3.2, "vy": 0.0, "yaw_rate": 0.0,
    "angular_velocity": [0.0, 0.0, 0.0], "mass": 1000.0, "com_local": [12.0, 4.0, 7.0],
    "plot_min": [0, 0, 0], "plot_max": [26, 13, 16], "aabb_min": [88.0, -4.0, -8.0], "aabb_max": [115.0, 10.0, 9.0],
    "keel_min_y": -4.0, "clearance_below": 5.0, "floor_below": -10, "clearance_at": [100.0, -4.0, 0.0],
    "unloaded_below": False, "ahead_dir": [1.0, 0.0], "floor_max_ahead": -10, "floor_max_ahead_dist": 16.0,
    "bumpers": [None, None, None, None], "bumper_min": None, "unloaded_ahead": False,
    "helm": {"pos": [21, 4, 5], "state": {"facing": "south", "launched": "true"},
             "nbt": {"Mode": "FOLLOW", "Target": 190.0, "Clearance": 5.0, "Writes": 1,
                     "Governor": {"State": "CLEAR", "Reason": ""}}},
    "deep_seas": {"cabin_sealed": True, "cabin_internal": 851, "hermetic": True, "hull_limit": 400, "cracks": 0,
                  "breached": False, "doomed": False},
    "contacts": {"count": 0, "callbacks": 0, "terrain_callbacks": 0, "last": []},
    "blocks": {COMPUTER: [{"pos": [22, 5, 8], "nbt": dict(HEALTHY_COMPUTER)}]},
    "run_id": "t-1", "boot_id": "boot-1",
    "command": {"ahead": True, "astern": False, "expected_hspeed": 3.2},
    "kinetics": {"thruster_seated": True, "thruster_speed": 64, "screw_speed": 64, "gearshift": "FORWARD",
                 "stress": 100, "capacity": 512},
    "clock": {"frozen": False, "sable_paused": False, "tps": 20.0},
    "hull": {"limit": 400, "hermetic": True, "cracks": 0, "water_in_plot": False},
    "crew": {"deaths": 0},
    "oracle": {"known": True, "clearance": 5.0, "floor_below": -10, "at": [100, -10, 0], "swept_clearance": 5.0,
               "com_source": "telemetry"},
}


def computer(**fields) -> dict:
    """A `blocks` change that gives the onboard computer these NBT fields over the healthy ones."""
    return {COMPUTER: [{"pos": [22, 5, 8], "nbt": {**HEALTHY_COMPUTER, **fields}}]}


def governor(**fields) -> dict:
    """A `helm` change that sets the governor compound."""
    return {"nbt": {"Governor": fields}}


def merge(base: dict, changes: dict) -> dict:
    for key, value in changes.items():
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            merge(base[key], value)
        else:
            base[key] = value
    return base


def sample(tick: int = 0, **changes) -> dict:
    return merge(copy.deepcopy(HEALTHY), {"tick": tick, **changes})


def run(seconds: float, every_s: float = 1.0, start_s: float = 0.0, **changes) -> list[dict]:
    """Samples every every_s seconds for `seconds`, all sharing the same changes."""
    count = int(seconds / every_s) + 1
    return [sample(int((start_s + i * every_s) * 20), **copy.deepcopy(changes)) for i in range(count)]


def stalled(seconds: float = 12.0, **changes) -> list[dict]:
    """A ship told to go ahead that does not move."""
    return run(seconds, hspeed=0.0, vy=0.0, **changes)
