import math

import numpy as np
import pytest

import start_sub

from e2e import oracle
from e2e.terrain import NO_DATA, Heightfield

FLOOR_TOP = -14
SHAPE = oracle.hull_shape()


def flat_field(size=300, origin=-150, top=FLOOR_TOP) -> Heightfield:
    return Heightfield(np.full((size, size), top, np.int16), origin, origin)


def level_sample(keel_gap: float, x: float = 0.0, **changes) -> dict:
    """The start sub, level and bow east, its keel keel_gap above the top face of a floor whose top block is y -14."""
    com_y = SHAPE.com[1]
    return {"loaded": True, "pos": [x, FLOOR_TOP + 1 + keel_gap + com_y, 0.0], "quat": [0.0, 0.0, 0.0, 1.0], **changes}


def gap(sample, field=None):
    return oracle.clearance(sample, field or flat_field(), SHAPE)[0]


def test_the_underside_is_the_keel_and_the_centre_of_mass_is_inside_the_hull():
    assert SHAPE.underside[:, 1].min() == 0
    assert len(SHAPE.underside) > 400
    x, y, z = SHAPE.com
    assert -10 < x < 14 and 2 < y < 8 and abs(z) < 1.5
    assert SHAPE.min_corner[1] == 0


def test_level_hull_clearance_is_the_keel_gap_from_the_floors_top_face():
    assert gap(level_sample(3.0)) == pytest.approx(3.0)
    assert gap(level_sample(0.0)) == pytest.approx(0.0)
    _, floor, at = oracle.clearance(level_sample(3.0), flat_field(), SHAPE)
    assert floor == FLOOR_TOP and at[1] == FLOOR_TOP


def test_heading_does_not_change_a_level_hulls_gap_over_a_flat_floor():
    for heading in (0, 45, 90, 213):
        sample = {k: v for k, v in level_sample(3.0).items() if k != "quat"}
        assert gap({**sample, "heading": heading}) == pytest.approx(3.0)


def test_a_compass_heading_turns_the_bow():
    bow = np.array([1.0, 0.0, 0.0])
    assert oracle.compass_rotation(90) @ bow == pytest.approx([1, 0, 0])
    assert oracle.compass_rotation(180) @ bow == pytest.approx([0, 0, 1])
    assert oracle.compass_rotation(0) @ bow == pytest.approx([0, 0, -1])


def test_a_pitch_either_way_brings_the_keel_closer():
    half = math.sin(math.radians(10) / 2)
    w = math.cos(math.radians(10) / 2)
    nose_down = gap(level_sample(3.0, quat=[0.0, 0.0, -half, w]))
    nose_up = gap(level_sample(3.0, quat=[0.0, 0.0, half, w]))
    assert nose_down < 3.0 and nose_up < 3.0
    assert 0.0 < min(nose_down, nose_up)


def test_the_telemetry_centre_of_mass_places_the_hull():
    """com_local - plot_min is where the mass sits in the ship; moving it forward moves the hull aft of the pose."""
    sample = level_sample(3.0, x=0.0)
    model = oracle.world_points(sample, SHAPE)
    com = np.array(SHAPE.com) - np.array(SHAPE.min_corner)
    told = {**sample, "plot_min": [100, 64, 100], "com_local": list(com + [100 + 1.0, 64, 100])}
    assert oracle.com_in_build(told, SHAPE)[1] == "telemetry"
    shifted = oracle.world_points(told, SHAPE)
    assert shifted[:, 0] == pytest.approx(model[:, 0] - 1.0)
    assert shifted[:, 1] == pytest.approx(model[:, 1])


def test_a_rock_under_the_hull_is_found_and_located():
    field = flat_field()
    # The keel block amidships, build cell (0, 0, 0): its bottom face is at keel height.
    col_x, col_z = int(np.floor(0.5 - SHAPE.com[0])), int(np.floor(0.5 - SHAPE.com[2]))
    field.tops[150 + col_x, 150 + col_z] = -8
    value, floor, where = oracle.clearance(level_sample(3.0), field, SHAPE)
    assert floor == -8 and where == (col_x, -8, col_z)
    assert value == pytest.approx(3.0 - (-8 - FLOOR_TOP))


def test_unknown_columns_make_the_answer_unknown():
    field = flat_field()
    field.tops[150, 150] = NO_DATA
    value, floor, where = oracle.clearance(level_sample(3.0), field, SHAPE)
    assert math.isnan(value) and floor is None and where is None


def test_a_rock_between_two_samples_is_seen_by_the_swept_gap():
    field = flat_field()
    field.tops[150 + 40, 140:160] = FLOOR_TOP + 2
    before, after = level_sample(1.0, x=0.0), level_sample(1.0, x=80.0)
    assert gap(before, field) == pytest.approx(1.0) and gap(after, field) == pytest.approx(1.0)
    assert oracle.swept_clearance(before, after, field, SHAPE) == pytest.approx(-1.0)


def test_annotate_adds_an_oracle_block():
    samples = [level_sample(3.0), level_sample(3.0, x=2.0)]
    oracle.annotate(samples, flat_field(), SHAPE)
    block = samples[1]["oracle"]
    assert block["known"] and block["clearance"] == pytest.approx(3.0) and block["floor_below"] == FLOOR_TOP
    assert block["swept_clearance"] == pytest.approx(3.0) and block["com_source"] == "model"
    unknown = oracle.annotate([level_sample(3.0)], Heightfield(np.full((4, 4), NO_DATA, np.int16), 0, 0), SHAPE)
    assert unknown[0]["oracle"] == {"known": False, "clearance": None, "clearance_range": None, "floor_below": None,
                                    "at": None, "swept_clearance": None, "com_source": "model"}
    skipped = oracle.annotate([{"loaded": False}], flat_field(), SHAPE)
    assert "oracle" not in skipped[0]


def test_the_oracle_agrees_with_the_mod_on_a_real_launch():
    """`/packpack ship json` right after a headless launch of the cigar (sub.launch_hover, 2026-12-10): the keel
    rests in the crater, whose floor is flat at y -16. The two sides share no code, so agreeing here checks the frames and the floor rule."""
    import json
    from pathlib import Path
    line = json.loads((Path(__file__).parent / "fixtures" / "ship_launched_cigar.json").read_text())
    telemetry_com, source = oracle.com_in_build(line, SHAPE)
    assert source == "telemetry"
    assert telemetry_com == pytest.approx(SHAPE.com, abs=0.1)
    crater_floor = FLOOR_TOP - start_sub.CRASH_SINK
    gap, floor, _ = oracle.clearance(line, flat_field(top=crater_floor), SHAPE)
    assert floor == line["floor_below"] == crater_floor
    assert gap == pytest.approx(line["clearance_below"], abs=0.1)


def test_the_pose_precision_covers_what_rounding_the_telemetry_moves_a_hull_point():
    rng = np.random.default_rng(7)
    precision = oracle.pose_precision(SHAPE)
    assert 0.001 < precision < 0.01
    for _ in range(200):
        quat = rng.normal(size=4)
        quat /= np.linalg.norm(quat)
        exact = {"pos": list(rng.uniform(-500, 500, size=3)), "quat": list(quat)}
        rounded = {"pos": [round(v, 4) for v in exact["pos"]], "quat": [round(v, 4) for v in exact["quat"]]}
        moved = np.linalg.norm(oracle.world_points(exact, SHAPE) - oracle.world_points(rounded, SHAPE), axis=1)
        assert moved.max() <= precision


def test_a_corner_just_short_of_a_step_reads_both_columns_in_the_range():
    """The hull's widest corners sit 0.0005 short of a column edge, and the floor steps up just past it."""
    z_max = SHAPE.underside[:, 2].max()
    edge_y = SHAPE.underside[SHAPE.underside[:, 2] == z_max][:, 1].min()
    step = int(edge_y) + 2
    sample = level_sample(3.0)
    sample["pos"][2] = SHAPE.com[2] - 0.0005
    field = flat_field()
    tops = field.tops.copy()
    tops[:, int(z_max) - field.z0:] = FLOOR_TOP + step
    stepped = Heightfield(tops, field.x0, field.z0)
    precision = oracle.pose_precision(SHAPE)
    assert gap(sample, stepped) == pytest.approx(3.0)
    low, high = oracle.clearance_range(sample, stepped, SHAPE)
    assert low == pytest.approx(3.0 + edge_y - step - precision)
    assert high == pytest.approx(3.0 + precision)
    far = level_sample(3.0)
    assert oracle.clearance_range(far, stepped, SHAPE)[0] == pytest.approx(3.0 - precision)


def test_a_glass_tube_far_over_the_hull_is_not_the_floor_it_sits_on():
    """A ship in a ravine under a tube that bridges it stands over the ravine's floor, not over the tube."""
    from e2e.terrain import Occupancy
    floor = -214
    hard = np.zeros((300, 262, 300), dtype=bool)
    hard[:, 0:2, :] = True
    hard[:, 200:204, :] = True
    occupancy = Occupancy(hard, -150, floor, -150)
    tube_top = floor + 203
    field = flat_field(top=tube_top)
    sample = {"loaded": True, "pos": [0.0, floor + 2 + 30 + SHAPE.com[1], 0.0], "quat": [0.0, 0.0, 0.0, 1.0]}
    assert oracle.clearance(sample, field, SHAPE)[0] < -100, "read from the column's top the tube is ground the hull is inside"
    value, found, _ = oracle.clearance(sample, field, SHAPE, occupancy)
    assert value == pytest.approx(30.0) and found == floor + 1
    inside = {**sample, "pos": [0.0, tube_top - 2 + SHAPE.com[1], 0.0]}
    assert oracle.clearance(inside, field, SHAPE, occupancy)[0] < 0, "a hull in the tube itself is still in the ground"
