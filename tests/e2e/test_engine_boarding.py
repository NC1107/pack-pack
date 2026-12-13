from e2e import boarding_climb


def test_the_shut_side_door_is_aimed_at_on_its_south_face():
    assert boarding_climb.leaf_centre("south", "left", False) == (0.5, 3 / 32)


def test_the_open_side_door_is_aimed_at_where_its_leaf_swung_to():
    """The middle of the open doorway is air; the leaf of a left-hinged south door lies along the cell's east edge."""
    assert boarding_climb.leaf_centre("south", "left", True) == (29 / 32, 0.5)
    assert boarding_climb.leaf_centre("south", "right", True) == (3 / 32, 0.5)
