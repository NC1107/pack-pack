import math

import pytest
from synthetic import Grid, SimBody

from agent_play import steer
from agent_play.steer import Look, Steering, plan


def offsets(path):
    return [tuple(c) for c in path]


def test_the_grid_is_indexed_by_offsets_from_the_feet():
    grid = Grid("a").room(-3, 3, -3, 3)
    grid.cells[(2, 0, -1)] = "d"
    look = grid.look((0, 0, 0), radius=4)
    assert look.cell(2, 0, -1) == "d" and look.cell(0, -1, 0) == "s" and look.cell(0, 0, 0) == "a"
    assert look.cell(5, 0, 0) == "?" and look.cell(0, 9, 0) == "?"


def test_a_pplook_log_line_parses():
    look = Grid("a").room(-3, 3, -3, 3).look((0, 0, 0), radius=2)
    import json
    raw = {"tick": 5, "player": "Helmsman", "frame": "world", "ship": None, "feet": [0, 0, 0], "eye_in_water": False,
           "radius": 2, "layers": [{"dy": dy, "rows": look.layers[dy]} for dy in range(-2, 3)], "notable": []}
    line = "[12:00:00] [Server thread/INFO] [minecraft/MinecraftServer]: PPLOOK " + json.dumps(raw)
    assert Look.from_text(line).feet == (0, 0, 0)
    with pytest.raises(steer.SteerError):
        Look.from_text("nothing here")


def test_a_straight_walk_across_a_room():
    look = Grid().room(-6, 6, -6, 6).look((0, 0, 0))
    path = plan(look, (4, 0, 0), reach=0.5)
    assert path.complete and path.cells[-1] == (4, 0, 0) and len(path.cells) == 5


def test_a_wall_is_walked_around():
    grid = Grid().room(-6, 6, -6, 6)
    grid.fill((2, 0, -3), (2, 2, 3), "s")
    path = plan(grid.look((0, 0, 0)), (4, 0, 0), reach=0.5)
    assert path.complete
    assert all(grid.at(c) == "a" for c in path.cells)
    assert max(abs(c[2]) for c in path.cells) >= 4


def test_headroom_is_needed_a_low_ceiling_blocks_the_way():
    grid = Grid().room(-6, 6, -6, 6)
    grid.fill((2, 1, -6), (2, 1, 6), "s")
    blocked = plan(grid.look((0, 0, 0)), (4, 0, 0), reach=0.5)
    assert blocked is None or not blocked.complete


def test_a_closed_door_is_a_route_step_not_a_wall():
    grid = Grid().room(-6, 6, -6, 6)
    grid.fill((2, 0, -6), (2, 2, 6), "s")
    grid.fill((2, 0, 0), (2, 1, 0), "d")
    path = plan(grid.look((0, 0, 0)), (4, 0, 0), reach=0.5)
    assert path.complete and (2, 0, 0) in path.cells
    leg = steer.first_leg(grid.look((0, 0, 0)), path.cells)
    assert leg.cells == 1 and leg.door is None
    leg = steer.first_leg(grid.look((1, 0, 0)), [(0, 0, 0), (1, 0, 0), (2, 0, 0)])
    assert leg.door == (1, 0, 0) and leg.ticks == steer.MIN_TICKS


def test_one_block_steps_up_are_taken_with_a_jump():
    grid = Grid().room(-6, 6, -6, 6)
    grid.fill((2, 0, -6), (6, 0, 6), "s")
    grid.fill((2, 1, -6), (6, 3, 6), "a")
    path = plan(grid.look((0, 0, 0)), (4, 1, 0), reach=0.5)
    assert path.complete and (2, 1, 0) in path.cells
    leg = steer.first_leg(grid.look((0, 0, 0)), [(0, 0, 0), (1, 0, 0), (2, 1, 0)])
    assert leg.jump is False
    jump = steer.first_leg(grid.look((1, 0, 0)), [(0, 0, 0), (1, 1, 0)])
    assert jump.jump is True and jump.cells == 1


def test_a_ladder_is_climbed_not_jumped():
    grid = Grid().room(-6, 6, -6, 6, height=8)
    grid.fill((0, 0, 2), (0, 5, 2), "c")
    grid.fill((0, 0, 3), (0, 5, 3), "s")
    grid.fill((0, 5, 1), (0, 5, 1), "s")
    path = plan(grid.look((0, 0, 2)), (0, 4, 0), reach=0.5)
    assert path.complete and path.cells[-1] == (0, 4, 0)
    leg = steer.first_leg(grid.look((0, 0, 2)), path.cells)
    assert leg.climbing == 1 and leg.cells == 4


def sub_hatch() -> Grid:
    """The sub's hold hatch as a live run saw it: a ladder on its wall to the south, the open hatch over it climbable,
    the hold open to the east at the bottom and the deck to the east at the top."""
    grid = Grid().room(-6, 6, -6, 6, height=8)
    grid.fill((-6, 0, -6), (6, 2, 6), "s")
    grid.fill((1, 0, 0), (6, 1, 0), "a")
    grid.fill((0, 0, 0), (0, 2, 0), "c")
    return grid


def test_a_ladder_is_climbed_facing_its_wall_in_one_leg_and_the_player_kept_from_sliding_back():
    """Live, a released ladder slides the player to the bottom within a second, and forward climbs only into a wall:
    facing the exit side at the bottom walked out into the hold instead."""
    grid = sub_hatch()
    path = plan(grid.look((0, 0, 0)), (1, 3, 0), reach=0.5)
    assert path.complete and path.cells == [(0, 0, 0), (0, 1, 0), (0, 2, 0), (1, 3, 0)]
    leg = steer.first_leg(grid.look((0, 0, 0)), path.cells)
    assert leg.climbing == 1 and leg.cells == 2 and leg.heading in ((0, 0, 1), (0, 0, -1), (-1, 0, 0))
    assert steer.leg_input(leg) == {"forward": True, "sneak": True} and leg.keep == ("sneak",)
    top = steer.first_leg(grid.look((0, 2, 0)), [(0, 0, 0), (1, 1, 0)])
    assert top.heading == (1, 0, 0) and top.climbing == 1


def test_a_ladder_is_gone_down_by_letting_go():
    """Forward with sneak climbs up a ladder too, so going down holds nothing and slides."""
    grid = sub_hatch()
    leg = steer.first_leg(grid.look((0, 2, 0)), [(0, 0, 0), (0, -1, 0), (0, -2, 0)])
    assert leg.climbing == -1 and leg.cells == 2 and not any(steer.leg_input(leg).values()) and leg.keep == ()


def test_danger_and_unloaded_cells_are_never_stepped_on():
    grid = Grid().room(-6, 6, -6, 6)
    grid.fill((1, 0, -6), (1, 2, 6), "x")
    assert plan(grid.look((0, 0, 0)), (4, 0, 0), reach=0.5) is None


def test_a_target_past_the_grid_gets_a_partial_path_toward_it():
    look = Grid().room(-30, 30, -30, 30).look((0, 0, 0), radius=6)
    path = plan(look, (20, 0, 0), reach=2)
    assert not path.complete and path.cells[-1][0] == 6


def test_swimming_plans_through_water_in_all_directions():
    grid = Grid("w")
    look = grid.look((0, 0, 0))
    path = plan(look, (3, 2, 0), reach=0.5, mode="swim")
    assert path.complete and path.wet and path.cells[-1] == (3, 2, 0)
    assert plan(look, (3, 0, 0), reach=0.5, mode="walk") is None


def test_first_leg_runs_ten_to_twenty_ticks_on_a_straight_path():
    grid = Grid().room(-12, 12, -3, 3)
    look = grid.look((-5, 0, 0), radius=8)
    path = plan(look, (10, 0, 0), reach=0.5)
    leg = steer.first_leg(look, path.cells)
    assert leg.cells == 4 and 10 <= leg.ticks <= steer.MAX_TICKS


def test_yaw_and_pitch_follow_minecrafts_conventions():
    assert steer.yaw_pitch((0, 0, 1)) == (0.0, -0.0)
    assert round(steer.yaw_pitch((-1, 0, 0))[0]) == 90 and round(steer.yaw_pitch((1, 0, 0))[0]) == -90
    assert abs(steer.yaw_pitch((0, 1, 1))[1] + 45) < 1e-6 and abs(steer.yaw_pitch((0, -1, 1))[1] - 45) < 1e-6


def test_a_ships_local_heading_is_turned_by_its_pose_into_a_world_heading():
    half = math.sqrt(0.5)
    ship = {"id": "u", "pose": {"pos": [0, 0, 0], "quat": [0, half, 0, half]}}
    look = Grid().room(-6, 6, -6, 6).look((0, 0, 0), frame="ship", ship=ship)
    x, y, z = steer.ship_to_world_direction(look, (0.0, 0.0, 1.0))
    assert (round(x, 6), round(y, 6), round(z, 6)) == (1.0, 0.0, 0.0)
    world = Grid().room(-6, 6, -6, 6).look((0, 0, 0))
    assert steer.ship_to_world_direction(world, (0.0, 0.0, 1.0)) == (0.0, 0.0, 1.0)


def test_goto_walks_a_room_to_the_target_and_keeps_the_legs_short():
    grid = Grid().room(-12, 12, -12, 12)
    body = SimBody(grid, (-8, 0, -8))
    result = Steering(body).goto((6, 0, 5), reach=1.0, timeout_s=60)
    assert result.ok and result.code == "reached"
    assert math.dist(body.feet, (6, 0, 5)) <= 1.5
    assert body.holds and all(ticks <= steer.MAX_TICKS for _, _, _, ticks in body.holds)
    assert len(body.leases) == len(body.holds)


def test_goto_opens_a_door_on_the_way():
    grid = Grid().room(-8, 8, -8, 8)
    grid.fill((2, 0, -8), (2, 2, 8), "s")
    grid.fill((2, 0, 0), (2, 1, 0), "d")
    body = SimBody(grid, (-3, 0, 0))
    result = Steering(body).goto((6, 0, 0), reach=1.0, timeout_s=60)
    assert result.ok and body.doors and all(cell[0] == 2 and cell[2] == 0 for cell in body.doors)


def test_a_door_that_stays_shut_ends_the_goto():
    grid = Grid().room(-8, 8, -8, 8)
    grid.fill((2, 0, -8), (2, 2, 8), "s")
    grid.fill((2, 0, 0), (2, 1, 0), "d")
    body = SimBody(grid, (-3, 0, 0))
    body.open_door = lambda look, cell: body.doors.append(cell)
    result = Steering(body).goto((6, 0, 0), reach=1.0, timeout_s=60)
    assert not result.ok and result.code == "door_stuck"


def test_goto_refuses_a_wet_leg_without_the_suit_and_takes_it_with_one():
    grid = Grid("w")
    unsuited = Steering(SimBody(grid, (0, 0, 0), suited=False)).goto((6, 0, 0), reach=1.0, timeout_s=30)
    assert not unsuited.ok and unsuited.code == "no_suit"
    body = SimBody(grid, (0, 0, 0), suited=True)
    suited = Steering(body).goto((6, 0, 0), reach=1.0, timeout_s=30)
    assert suited.ok and body.holds


def test_a_swim_leg_stops_when_the_air_runs_low():
    result = Steering(SimBody(Grid("w"), (0, 0, 0), suited=True, air=30)).goto((6, 0, 0), reach=1.0, timeout_s=30)
    assert not result.ok and result.code == "low_air"


def test_a_rescue_stops_the_goto_at_once():
    body = SimBody(Grid().room(-12, 12, -12, 12), (-8, 0, 0))
    body.rescue_after = 1
    result = Steering(body).goto((8, 0, 0), reach=1.0, timeout_s=60)
    assert not result.ok and result.code == "rescued" and len(body.holds) == 1


def test_a_body_that_does_not_move_is_stuck_after_three_legs():
    body = SimBody(Grid().room(-12, 12, -12, 12), (-8, 0, 0))
    body.frozen = True
    result = Steering(body).goto((8, 0, 0), reach=1.0, timeout_s=60)
    assert not result.ok and result.code == "stuck" and len(body.holds) == steer.STUCK_LIMIT


def test_a_cell_the_grid_calls_walkable_but_blocks_the_player_is_learned_and_walked_around():
    body = SimBody(Grid().room(-12, 12, -12, 12), (-8, 0, 0))
    body.ghost_walls = {(-3, 0, z) for z in range(-1, 2)}
    result = Steering(body).goto((4, 0, 0), reach=1.0, timeout_s=60)
    assert result.ok and body.feet[0] >= 3


def test_the_goto_times_out():
    clock = iter(range(0, 1000, 20))
    body = SimBody(Grid().room(-12, 12, -12, 12), (-8, 0, 0))
    body.frozen = False
    result = Steering(body, clock=lambda: float(next(clock))).goto((8, 0, 0), reach=0.1, timeout_s=30)
    assert not result.ok and result.code == "timeout"


def test_a_ship_target_stays_in_ship_coordinates_and_a_frame_change_is_reported():
    ship = {"id": "u", "pose": {"pos": [100, -20, 40], "quat": [0, 0, 0, 1]}}
    grid = Grid().room(-12, 12, -12, 12)
    body = SimBody(grid, (-4, 0, 0), ship=ship)
    result = Steering(body).goto((4, 0, 0), reach=1.0, timeout_s=30)
    assert result.ok and result.frame == "ship"
    body = SimBody(grid, (-4, 0, 0), ship=ship)
    original = body.look

    def flip(radius):
        look = original(radius)
        body.frame = "world"
        return look

    body.look = flip
    changed = Steering(body).goto((4, 0, 0), reach=1.0, timeout_s=30, frame="ship")
    assert not changed.ok and changed.code == "frame_changed"


def test_a_target_with_no_way_through_reports_no_path():
    grid = Grid().room(-12, 12, -12, 12)
    grid.fill((1, 0, -12), (1, 2, 12), "s")
    result = Steering(SimBody(grid, (-4, 0, 0))).goto((8, 0, 0), reach=1.0, timeout_s=30)
    assert not result.ok and result.code in ("no_path", "no_progress", "stuck")


@pytest.mark.parametrize("target", [(6.5, 0.5, 5.5), (7.5, 0.5, 4.5), (-3.5, 0.5, -4.5), (-2.5, 0.5, -3.5),
                                    (-0.5, 0.5, 0.5), (0.5, 0.5, -0.5)])
def test_a_block_centre_target_is_the_cell_it_is_in_on_both_parities_and_below_zero(target):
    body = SimBody(Grid().room(-12, 12, -12, 12), (-9, 0, 9))
    result = Steering(body).goto(target, reach=0.5, timeout_s=60)
    assert result.ok and body.feet == tuple(math.floor(v) for v in target)


def test_a_climb_that_has_not_topped_out_yet_is_tried_again_not_walled_off():
    """Live, the step off the hatch's ladder sometimes left the feet in the same cell; marking that as a thin wall made
    the next plan fail with no_path one block below the deck."""
    body = SimBody(sub_hatch(), (0, 0, 0))
    result = Steering(body).goto((1, 3, 0), reach=0.5, timeout_s=30)
    assert result.code == "stuck" and len(body.holds) == steer.STUCK_LIMIT
    assert all(keys == {"forward": True, "sneak": True} for _, _, keys, _ in body.holds) and body.kept == ()


def test_a_drop_is_held_long_enough_to_carry_over_a_rim_and_a_flat_step_is_not():
    grid = sub_hatch()
    drop = steer.first_leg(grid.look((-1, 3, 0)), [(0, 0, 0), (1, -1, 0)])
    flat = steer.first_leg(grid.look((-2, 3, 0)), [(0, 0, 0), (1, 0, 0)])
    assert drop.ticks == 6 and flat.ticks == steer.MIN_TICKS
