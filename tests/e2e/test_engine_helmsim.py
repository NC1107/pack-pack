import json
import math
from pathlib import Path

import numpy as np
import pytest

from e2e import helmsim, route
from e2e.helmsim import ARRIVED, CONTACT, STALLED, GovInput, GovState, Route
from e2e.terrain import Heightfield

FIXTURES = Path(__file__).parent / "fixtures"
FLOOR = -14
CONSTANTS = helmsim.load_constants()


def build_field(profile, x0=0, x1=260, z0=-40, z1=40) -> Heightfield:
    """A floor whose top block y is profile(x), the same across z."""
    xs = np.arange(x0, x1)
    column = np.array([profile(int(x)) for x in xs], np.int16)
    return Heightfield(np.repeat(column[:, None], z1 - z0, axis=1), x0, z0)


def flat(x):
    return FLOOR


def foot_of_ridge(x):
    """A 1:1 ramp from x 90 up to a 20 high plateau."""
    return FLOOR + int(np.clip(x - 90, 0, 20))


def ridge(x):
    """A 1:1 ramp 20 high from x 80 to 100, a plateau to x 120, and the same way down."""
    return FLOOR + int(np.clip(min(x - 80, 120 - x + 20), 0, 20)) if 80 <= x <= 140 else FLOOR


def fly(field, mode, start=(40.0, 0.0), end=(210.0, 0.0), **kwargs):
    spec = Route((start, end))
    return route.check_route(field, spec, mode, CONSTANTS, **kwargs)


def test_the_governor_fixture_covers_every_step_and_the_hysteresis():
    cases = governor_cases()
    assert {c["expect"]["limit"] for c in cases} == set(helmsim.STEPS)
    assert {c["expect"]["reason"] for c in cases} == {None, *helmsim.REASONS}
    assert any(c["state"]["limit"] < c["expect"]["limit"] for c in cases), "a case that steps up"
    assert any(c["state"]["limit"] > c["expect"]["limit"] for c in cases), "a case that steps down"
    assert any(0 < c["expect"]["up_ticks"] for c in cases), "a case that is counting"


def test_the_constants_file_is_the_one_the_java_helm_reads():
    raw = json.loads(helmsim.CONSTANTS_PATH.read_text())
    assert raw["version"] == 1
    assert CONSTANTS.governor.vy_climb == raw["governor"]["vy_climb"]
    assert CONSTANTS.depth.ceiling_y == raw["depth"]["ceiling_y"]
    assert CONSTANTS.plant.cruise_mps == raw["plant"]["cruise_mps"]
    assert set(raw["frequencies"]) >= {"AHEAD", "ASTERN", "PORT", "STBD", "RISE", "DIVE", "FOLLOW", "GOVERNOR", "BRAKE"}


def governor_cases():
    return json.loads((FIXTURES / "governor_cases.json").read_text())["cases"]


@pytest.mark.parametrize("case", governor_cases(), ids=lambda case: case["name"])
def test_governor_cases(case):
    given = case["input"]
    samples = tuple((d, math.nan if s is None else s) for d, s in given["samples"])
    state = GovState(**case["state"])
    inp = GovInput(given["keel"], samples, given["walls"], given.get("launching", False), given.get("clearance_below"))
    result = helmsim.governor_step(CONSTANTS.governor, state, inp)
    expect = case["expect"]
    assert (result.limit, result.reason, result.up_ticks) == (expect["limit"], expect["reason"], expect["up_ticks"])


def test_follow_target_keeps_clearance_and_respects_the_ceiling_and_the_hull():
    depth, hull = CONSTANTS.depth, CONSTANTS.hull
    assert helmsim.follow_target(depth, hull, 0.0) == 5.0
    assert helmsim.follow_target(depth, hull, 0.0, clearance=1) == 4.0
    assert helmsim.follow_target(depth, hull, 0.0, clearance=99) == 16.0
    assert helmsim.follow_target(depth, hull, 400.0) == depth.ceiling_y - hull.sail_top
    shallow_rated = helmsim.Hull(hull_limit=200.0)
    assert helmsim.follow_target(depth, shallow_rated, -300.0) == depth.surface_y - 190.0 - depth.keel_to_depth_ref


def test_the_helm_writes_only_when_the_target_moves_a_metre():
    depth = CONSTANTS.depth
    assert helmsim.should_write(None, 5.0, depth)
    assert not helmsim.should_write(5.0, 5.9, depth)
    assert helmsim.should_write(5.0, 6.0, depth)
    assert helmsim.keel_to_depth(depth, helmsim.depth_to_keel(depth, 194)) == pytest.approx(194)


def test_flat_floor_is_a_clean_run_at_the_launch_clearance():
    field = build_field(flat)
    report = fly(field, "follow")
    assert report.ok and report.sim.outcome == ARRIVED
    assert report.sim.min_clearance == pytest.approx(3.0, abs=0.3)
    assert report.sim.governed_s == 0
    assert report.line.startswith("ROUTE OK min_clearance 3.")
    assert report.sim.eta_s == pytest.approx(170 / CONSTANTS.plant.cruise_mps, rel=0.15)
    assert fly(field, "flat").ok


def test_follow_climbs_a_one_to_one_ridge_and_passes():
    report = fly(build_field(ridge), "follow")
    assert report.ok, report.line
    assert report.sim.min_clearance >= 2.0
    assert report.sim.governed_s > 0


def test_hold_brakes_before_the_ridge_and_never_touches_it():
    report = fly(build_field(ridge), "hold")
    assert not report.ok
    assert report.sim.outcome == STALLED, report.line
    assert report.sim.min_clearance > 0
    assert report.sim.governed_s > 0
    assert "rising_ground" in report.sim.reason or "wall" in report.sim.reason
    assert report.line.startswith("ROUTE BLOCKED floor y=")


def test_hold_slows_down_the_steps_and_stops_short_without_stop_and_go():
    report = fly(build_field(foot_of_ridge), "hold", start=(40.0, 0.0), end=(125.0, 0.0), keel=-10.0)
    limits = [row["limit"] for row in report.sim.trace]
    first = next(i for i, limit in enumerate(limits) if limit < 1)
    descending = limits[first:]
    assert descending == sorted(descending, reverse=True), "no step is gained again while the ridge is still ahead"
    assert set(descending) == {0.5, 0.25, 0.125, 0.0}, "it goes down through every step"
    assert report.sim.min_clearance > 0
    assert report.sim.limited_s > 0 and report.sim.braked_s > 0


def test_the_speed_follows_the_drive_step():
    plant, gov = CONSTANTS.plant, CONSTANTS.governor
    for limit in helmsim.STEPS:
        v = 0.0
        for _ in range(400):
            v = helmsim.speed_step(plant, gov, v, True, limit)
        assert v == pytest.approx(plant.cruise_mps * limit, abs=0.01)
    assert helmsim.speed_step(plant, gov, 3.0, False, 1.0) < 3.0, "AHEAD released: the sub coasts down"


def test_follow_over_the_ridge_is_limited_and_never_braked():
    report = fly(build_field(ridge), "follow")
    assert report.ok
    assert report.sim.braked_s == 0
    assert report.sim.limited_s > 0
    assert f"braked 0 s limited {report.sim.limited_s:.0f} s" in report.line


def test_the_governor_decision_is_the_slowest_limit_under_cruise_with_walls_first():
    gov = CONSTANTS.governor
    inp = GovInput(-10, ((4.0, -9.0),), {"centre": 4.0})
    decision = helmsim.governor_decision(gov, inp)
    assert decision.reason == "wall"
    assert decision.speed_limit == pytest.approx(4.0 / (gov.lag_s + 3.0 / gov.vy_climb))
    assert helmsim.governor_decision(gov, GovInput(-10, ((4.0, -13.0),))).speed_limit == gov.cruise_mps


def test_with_the_governor_off_hold_runs_into_the_ridge():
    report = fly(build_field(ridge), "hold", governor_on=False)
    assert report.sim.outcome == CONTACT
    assert report.sim.min_clearance < 0
    assert 80 <= report.sim.floor_at[0] <= 120


def test_flat_mode_reports_the_grounding_with_the_floor_it_hit():
    report = fly(build_field(ridge), "flat")
    assert report.sim.outcome == CONTACT
    assert report.line.startswith("ROUTE BLOCKED floor y=")
    # TargetDepth is whole metres, so the keel the start asked for (-10.0) settles at the next hover below it.
    assert "keel -9.6" in report.line and "clearance -" in report.line


def real_ridge():
    return Heightfield.load(FIXTURES / "ridge_slice.npy")


def test_the_real_ridge_grounds_a_flat_flight_near_x_90_and_follow_clears_it():
    field = real_ridge()
    grounded = fly(field, "flat", start=(50.0, 0.0), end=(150.0, 0.0), keel=-10.0)
    assert grounded.sim.outcome == CONTACT
    assert 85 <= grounded.sim.floor_at[0] <= 105, grounded.line
    followed = fly(field, "follow", start=(50.0, 0.0), end=(150.0, 0.0), keel=-10.0)
    assert followed.ok, followed.line
    assert followed.sim.min_clearance >= 2.0


def test_chunks_that_are_not_loaded_make_the_governor_brake():
    """Unknown floor ahead is an unloaded chunk to the helm: it brakes before the hull gets there."""
    short = build_field(flat, x1=120)
    sim = helmsim.simulate(short, Route(((40.0, 0.0), (150.0, 0.0))), "follow", CONSTANTS, start_keel=-10.0)
    assert sim.outcome == STALLED
    assert "unloaded" in sim.reason


def test_a_route_check_over_unmapped_floor_fails_instead_of_passing():
    short = build_field(flat, x1=120)
    report = fly(short, "follow", start=(40.0, 0.0), end=(150.0, 0.0))
    assert not report.ok and report.sim.outcome == helmsim.UNMAPPED
    assert report.checks == {"floor mapped under the whole route": False}
    assert report.line.startswith("ROUTE UNMAPPED at (")


def test_the_pilot_turns_at_a_limited_rate_and_cuts_the_corner():
    field = build_field(flat, x1=300, z0=-200, z1=200)
    corner = Route(((40.0, 0.0), (200.0, 0.0), (200.0, 120.0)))
    sim = helmsim.simulate(field, corner, "follow", CONSTANTS, start_keel=-10.0)
    assert sim.outcome == ARRIVED
    headings = [row["heading"] for row in sim.trace]
    rates = np.abs(np.diff(headings)) / 1.0
    assert rates.max() <= math.degrees(CONSTANTS.yaw.omega_max) + 0.5


def test_route_specs_name_a_route_or_list_waypoints():
    assert route.parse_route("straight").points[0] == (2, 0)
    assert route.parse_route("0,0;10,5;20,-5").points == ((0.0, 0.0), (10.0, 5.0), (20.0, -5.0))
    with pytest.raises(ValueError):
        route.parse_route("nowhere")
    assert route.parse_mode("hold:194") == ("hold", 194.0)
    assert route.parse_mode("flat") == ("flat", None)
    with pytest.raises(ValueError):
        route.parse_mode("sideways")


def test_the_named_routes_start_at_the_deck_and_end_at_the_airlock():
    for name in ("straight", "east", "south"):
        points = route.named_route(name).points
        assert points[0] == (2, 0)
        assert 540 <= points[-1][0] <= 580 and points[-1][1] == 127
