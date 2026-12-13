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
    commands = ramp.commands(floor=-14, x0=60, length=20, half_width=12, height=20, plateau=5)
    assert len(commands) == 25
    assert commands[0] == "fill 60 -13 -12 60 -13 12 minecraft:stone"
    assert commands[19].startswith("fill 79 -13 -12 79 6 12")
    assert commands[24].startswith("fill 84 -13 -12 84 6 12"), "a plateau as high as the ramp"


def test_the_approach_is_levelled_to_one_floor_by_filling_lows_and_carving_highs():
    import numpy as np

    tops = np.array([[-16, -16, -14], [-14, -14, -14], [-10, -15, -14]])
    commands = ramp.level_commands(tops, x_start=20, floor=-14, half_width=12)
    assert commands == [
        "fill 20 -16 -12 20 -14 12 minecraft:stone",
        "fill 22 -15 -12 22 -14 12 minecraft:stone",
        "fill 22 -13 -12 22 -10 12 minecraft:water",
    ]


def test_the_first_contact_is_read_from_the_log_at_the_moment_it_appeared():
    from e2e.scenarios.sub import first_contact

    def sample(tick, count, last):
        return {"tick": tick, "contacts": {"count": count, "callbacks": 0, "terrain_callbacks": 0, "last": last}}

    hit = {"tick": 61, "impact_velocity": 2.0, "pos": [70.0, -8.0, 0.0], "terrain": True}
    window = [sample(0, 10, [{"tick": -5, "impact_velocity": 1.0, "pos": [0.0, 0.0, 0.0], "terrain": True}]),
              sample(20, 10, []), sample(60, 11, [hit]), sample(80, 40, [hit])]
    assert first_contact(window) == [70.0, -8.0, 0.0]
    assert first_contact(window[:2]) is None


def test_the_first_contact_is_the_oldest_when_several_landed_in_one_chunk():
    from e2e.scenarios.sub import first_contact

    def hit(tick, x):
        return {"tick": tick, "impact_velocity": 2.0, "pos": [x, -8.0, 0.0], "terrain": True}

    def sample(tick, count, last):
        return {"tick": tick, "contacts": {"count": count, "callbacks": 0, "terrain_callbacks": 0, "last": last}}

    window = [sample(0, 10, []), sample(20, 13, [hit(3, 61.0), hit(9, 62.5), hit(15, 64.0)])]
    assert first_contact(window) == [61.0, -8.0, 0.0]


def test_a_contact_in_the_baseline_sample_is_not_the_first_of_the_window():
    from e2e.scenarios.sub import first_contact

    def sample(tick, count, last):
        return {"tick": tick, "contacts": {"count": count, "callbacks": 0, "terrain_callbacks": 0, "last": last}}

    old = {"tick": 0, "impact_velocity": 2.0, "pos": [1.0, 0.0, 0.0], "terrain": True}
    new = {"tick": 30, "impact_velocity": 2.0, "pos": [70.0, 0.0, 0.0], "terrain": True}
    assert first_contact([sample(0, 4, [old]), sample(20, 4, [old]), sample(40, 5, [old, new])]) == [70.0, 0.0, 0.0]


class HoveringFlight:
    def __init__(self, keels):
        self.keels, self.held = list(keels), None

    def hold_keel(self, keel_y):
        self.held = keel_y

    def run(self, seconds, until=None):
        taken = []
        for keel in self.keels:
            taken.append({"keel_min_y": keel})
            if until and until(taken[-1]):
                break
        return taken


def test_hover_at_keel_passes_within_the_band_and_is_invalid_outside_it(tmp_path):
    import pytest

    from e2e.result import Run
    from e2e.scenarios import Invalid
    from e2e.scenarios.context import Context, Options
    from e2e.scenarios.sub import hover_at_keel

    ctx = Context(Run.child("t", tmp_path / "ok"), Options())
    flight = HoveringFlight([-14.0, -9.0, -6.8])
    hover_at_keel(ctx, flight, -6.0)
    assert flight.held == -6.0 and ctx.run.checks[-1].passed

    ctx = Context(Run.child("t", tmp_path / "bad"), Options())
    with pytest.raises(Invalid):
        hover_at_keel(ctx, HoveringFlight([-14.0, -12.0, -9.0]), -6.0)
    assert not ctx.run.checks[-1].passed
