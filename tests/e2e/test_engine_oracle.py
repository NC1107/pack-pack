import math

import numpy as np
import pytest

from e2e import oracle
from e2e.terrain import NO_DATA, Heightfield

FLOOR_TOP = -14


def flat_field(size=200, origin=-100) -> Heightfield:
    return Heightfield(np.full((size, size), FLOOR_TOP, np.int16), origin, origin)


def level_sample(keel_gap: float, **changes) -> dict:
    """The start sub with its keel keel_gap above a floor whose upper face is at y -13."""
    com_y = -13 + keel_gap + oracle.DEFAULT_COM[1]
    return {"pose": {"x": 0.0, "y": com_y, "z": 0.0}, "heading": 0.0, **changes}


def gap(sample, field=None):
    return oracle.clearance(sample, field or flat_field(), oracle.cigar_underside())[0]


def test_the_keel_line_is_the_lowest_part_of_the_hull():
    under = oracle.cigar_underside()
    assert under[:, 1].min() == pytest.approx(-oracle.DEFAULT_COM[1])
    assert len(under) > 400


def test_level_hull_clearance_is_the_keel_gap():
    assert gap(level_sample(3.0)) == pytest.approx(3.0)
    assert gap(level_sample(0.0)) == pytest.approx(0.0)


def test_heading_does_not_change_a_level_hulls_gap_over_a_flat_floor():
    assert all(gap(level_sample(3.0, heading=h)) == pytest.approx(3.0) for h in (0, 45, 90, 213))


def test_a_pitch_either_way_brings_an_end_of_the_hull_closer():
    half = math.sin(math.radians(10) / 2)
    pitched = level_sample(3.0, quaternion={"x": 0.0, "y": 0.0, "z": -half, "w": math.cos(math.radians(10) / 2)})
    nose_down = gap(pitched)
    nose_up = gap(level_sample(3.0, quaternion={"x": 0.0, "y": 0.0, "z": half, "w": math.cos(math.radians(10) / 2)}))
    assert nose_down == pytest.approx(nose_up)
    assert 1.0 < nose_down < 2.0


def test_a_rock_under_the_stern_is_found_and_located():
    field = flat_field()
    field.tops[100 - 10 + 5, 100 + 1] = -8
    value, where = oracle.clearance(level_sample(3.0), field, oracle.cigar_underside())
    assert where == (-5, 1)
    assert value == pytest.approx(-3.0)


def test_unknown_columns_make_the_answer_unknown():
    field = flat_field()
    field.tops[110, 100] = NO_DATA
    value, where = oracle.clearance(level_sample(3.0), field, oracle.cigar_underside())
    assert math.isnan(value) and where is None


def test_annotate_adds_an_oracle_block():
    samples = [level_sample(3.0, aabb={"min": {"x": -12, "y": -10, "z": -6}, "max": {"x": 14, "y": 4, "z": 6}})]
    oracle.annotate(samples, flat_field())
    block = samples[0]["oracle"]
    assert block["known"] and block["clearance"] == pytest.approx(3.0) and block["aabb_floor_max"] == -13.0
    unknown = oracle.annotate([level_sample(3.0)], Heightfield(np.full((4, 4), NO_DATA, np.int16), 0, 0))[0]["oracle"]
    assert unknown == {"known": False, "clearance": None, "at": None, "aabb_floor_max": None}
