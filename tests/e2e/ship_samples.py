"""Builders of synthetic telemetry for the engine tests."""

from __future__ import annotations

import copy

HEALTHY = {
    "schema": "packpack-ship/1", "run_id": "t-1", "boot_id": "boot-1", "tick": 0, "uuid": "ship-1", "loaded": True,
    "forceloaded": True, "pose": {"x": 100.0, "y": 0.0, "z": 0.0}, "heading": 0.0, "hspeed": 3.2, "vy": 0.0,
    "mass": 1000.0, "keel_min_y": -4.0, "clearance_below": 5.0, "unloaded_ahead": False,
    "helm": {"mode": "FOLLOW", "target": 5.0, "clearance": 5.0, "writes": 1,
             "governor": {"enabled": True, "state": "CLEAR", "reason": None, "obstacle": None}},
    "command": {"ahead": True, "astern": False, "expected_hspeed": 3.2},
    "contacts": {"count": 0, "last": []},
    "blocks": {"computer": {"Depth": 190.0, "TargetDepth": 190.0, "Fill": 50, "Pumps": 2, "Status": "OK"},
               "kinetics": {"thruster_seated": True, "thruster_speed": 64, "screw_speed": 64, "gearshift": "FORWARD",
                            "stress": 100, "capacity": 512}},
    "clock": {"frozen": False, "sable_paused": False, "tps": 20.0},
    "hull": {"limit": 400, "hermetic": True, "cracks": 0, "water_in_plot": False},
    "crew": {"deaths": 0},
    "oracle": {"known": True, "clearance": 5.0, "at": [100, 0], "aabb_floor_max": -13.0},
    "aabb": {"min": {"x": 88, "y": -4, "z": -6}, "max": {"x": 112, "y": 10, "z": 6}},
}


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
