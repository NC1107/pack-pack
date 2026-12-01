"""The simulator's depth plant against the launched sub, and its constants against the file the Java helm reads."""

import json
import math
from pathlib import Path

import pytest

from e2e import helmsim
from e2e.helmsim import Motion, plant_step

FIXTURES = Path(__file__).parent / "fixtures"
CONSTANTS = helmsim.load_constants()
PLANT = CONSTANTS.plant
STEPS = json.loads((FIXTURES / "plant_steps.json").read_text())["steps"]


def keel_for_target_depth(depth: int) -> float:
    """A keel target in the middle of the whole metre that makes the helm write this TargetDepth."""
    return PLANT.surface_top - PLANT.pose_above_keel - PLANT.settle_below - depth - 0.5


def replay(step: dict) -> list[tuple[float, float]]:
    """(simulated depth, recorded depth) at every recorded sample of a step."""
    keel = PLANT.surface_top - PLANT.pose_above_keel - step["depth0"]
    state = Motion(keel=keel, fill=step["fill0"], vy=step["vy0"], last_fill=step["fill0"])
    target = keel_for_target_depth(step["target"])
    pairs, tick = [], 0
    for t, recorded in step["samples"]:
        while tick < round(t * 20):
            state = plant_step(PLANT, state, target)
            tick += 1
        pairs.append((PLANT.surface_top - PLANT.pose_above_keel - state.keel, recorded))
    return pairs


def rms(pairs) -> float:
    return math.sqrt(sum((a - b) ** 2 for a, b in pairs) / len(pairs))


def test_the_plant_reproduces_every_recorded_step_of_the_launched_sub():
    """Ten steps of 5 to 30 m up and down, recorded in game: the replay stays within a third of a metre rms."""
    assert len(STEPS) == 10
    for step in STEPS:
        pairs = replay(step)
        assert rms(pairs) < 0.35, (step["depth0"], step["target"])
        assert max(abs(a - b) for a, b in pairs) < 1.0, (step["depth0"], step["target"])


def test_a_twenty_metre_climb_starts_within_six_seconds_and_climbs_at_least_one_and_a_quarter_metres_a_second():
    step = next(s for s in STEPS if s["target"] == 169)
    depths = [a for a, _ in replay(step)]
    start = next(i for i, d in enumerate(depths) if d < depths[0] - 0.5)
    assert start <= 6
    rate = max(a - b for a, b in zip(depths, depths[1:], strict=False))
    assert rate >= 1.25


def test_a_dive_is_as_quick_and_settles_without_overshoot():
    step = next(s for s in STEPS if s["target"] == 189 and s["depth0"] < 170)
    depths = [a for a, _ in replay(step)]
    assert max(b - a for a, b in zip(depths, depths[1:], strict=False)) >= 1.0
    assert max(depths) < step["target"] + 1.0
    assert abs(depths[-1] - step["target"]) < 0.2


def test_the_helm_writes_whole_metres_that_hold_the_keel_at_or_above_the_target():
    assert helmsim.target_depth(PLANT, -8.0) == 189
    assert helmsim.target_depth(PLANT, -7.5) == 188
    assert helmsim.target_depth(PLANT, -7.6) == 189
    for keel in (-9.4, 0.0, 12.7, 30.1):
        depth = helmsim.target_depth(PLANT, keel)
        assert helmsim.depth_to_keel(CONSTANTS.depth, depth) >= keel - 1e-9


def test_the_plant_and_the_depth_section_agree_on_where_the_keel_sits():
    depth = CONSTANTS.depth
    assert PLANT.surface_top == depth.surface_y + 1
    assert PLANT.pose_above_keel - 1 + PLANT.settle_below == pytest.approx(depth.keel_to_depth_ref)


def test_every_plant_key_in_the_constants_file_is_read_by_the_simulator():
    raw = json.loads(helmsim.CONSTANTS_PATH.read_text())["plant"]
    unread = {key for key in raw if not key.startswith("_")} - {field.name for field in helmsim.fields(helmsim.Plant)}
    assert unread <= {"rpm", "k_rpm_floor", "lin_drag_k", "yaw_drag_k", "yaw_inertia", "mass"}, unread


def test_a_hovering_sub_stays_where_the_target_depth_puts_it():
    keel = PLANT.surface_top - PLANT.pose_above_keel - 189.0
    state = Motion(keel=keel)
    for _ in range(20 * 60):
        state = plant_step(PLANT, state, keel_for_target_depth(189))
    assert abs(state.keel - (keel - 0.02)) < 0.1
    assert abs(state.vy) < 0.05
