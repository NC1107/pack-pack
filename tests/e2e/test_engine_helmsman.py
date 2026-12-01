import pytest

from e2e import helmsman, ramp


@pytest.mark.parametrize("frm,to,expected", [
    ((0, 0), (0, -10), 0.0), ((0, 0), (10, 0), 90.0), ((0, 0), (0, 10), 180.0), ((0, 0), (-10, 0), 270.0),
    ((0, 0), (10, -10), 45.0),
])
def test_bearings_are_compass_bearings_with_z_growing_south(frm, to, expected):
    assert helmsman.bearing(frm, to) == pytest.approx(expected)


@pytest.mark.parametrize("heading,wanted,levers", [
    (90.0, 90.0, {"PORT": False, "STBD": False}),
    (90.0, 120.0, {"PORT": False, "STBD": True}),
    (90.0, 60.0, {"PORT": True, "STBD": False}),
    (350.0, 10.0, {"PORT": False, "STBD": True}),
    (10.0, 350.0, {"PORT": True, "STBD": False}),
    (90.0, 93.0, {"PORT": False, "STBD": False}),
])
def test_the_keeper_turns_the_short_way_and_leaves_a_deadband(heading, wanted, levers):
    assert helmsman.keeper_levers(heading, wanted) == levers


def test_waypoints_advance_inside_the_switch_radius_and_never_past_the_last():
    way = helmsman.Waypoints([(100.0, 0.0), (100.0, 100.0)])
    assert way.target == (100.0, 0.0)
    way.advance((50.0, 0.0))
    assert way.index == 0
    way.advance((95.0, 3.0))
    assert way.index == 1 and way.reached == [0]
    way.advance((100.0, 100.0))
    assert way.index == 1


def test_arrival_is_within_the_radius_of_the_last_point():
    way = helmsman.Waypoints([(0.0, 0.0), (300.0, 0.0)])
    assert not way.arrived((250.0, 0.0)) and way.arrived((281.0, 0.0))


def test_steering_reads_the_samples_pose_and_heading():
    way = helmsman.Waypoints([(100.0, 0.0)])
    sample = {"pos": [0.0, -5.0, 0.0], "heading": 45.0}
    assert way.steer(sample) == {"PORT": False, "STBD": True}


def test_the_ramp_climbs_one_block_per_block_and_stays_up():
    commands = ramp.commands(floor=-14, floor_min=-16, x0=60, length=20, half_width=12, height=20, plateau=5)
    assert len(commands) == 25
    assert commands[0] == "fill 60 -16 -12 60 -13 12 minecraft:stone"
    assert commands[19].startswith("fill 79 -16 -12 79 6 12")
    assert commands[24].startswith("fill 84 -16 -12 84 6 12"), "a plateau as high as the ramp"


def test_the_first_contact_is_read_from_the_log_at_the_moment_it_appeared():
    from e2e.scenarios.sub import first_contact

    def sample(tick, count, last):
        return {"tick": tick, "contacts": {"count": count, "callbacks": 0, "terrain_callbacks": 0, "last": last}}

    hit = {"tick": 61, "impact_velocity": 2.0, "pos": [70.0, -8.0, 0.0], "terrain": True}
    window = [sample(0, 10, [{"tick": -5, "impact_velocity": 1.0, "pos": [0.0, 0.0, 0.0], "terrain": True}]),
              sample(20, 10, []), sample(60, 11, [hit]), sample(80, 40, [hit])]
    assert first_contact(window) == [70.0, -8.0, 0.0]
    assert first_contact(window[:2]) is None
