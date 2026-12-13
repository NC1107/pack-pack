from e2e import find

REPLY = """survey_sub loot barrel: 42 -13 -109, 112 blocks north-east
supply_skiff: queued, not placed yet, planned around 64 24
first airlock: 575 -12 127, right here
nearest dome: 384 -13 128, 1 block south (click goes to its airlock)
"""


def test_the_places_with_a_position_are_read_by_name():
    found = find.parse(REPLY)
    assert found["survey_sub loot barrel"].cell == (42, -13, -109)
    assert (found["survey_sub loot barrel"].distance, found["survey_sub loot barrel"].point) == (112, "north-east")
    assert found["first airlock"].distance is None
    assert found["nearest dome"].cell == (384, -13, 128) and found["nearest dome"].distance == 1


def test_a_place_without_a_position_is_not_read_as_one():
    assert "supply_skiff" not in find.parse(REPLY)
    assert find.unplaced(REPLY) == ["supply_skiff"]
