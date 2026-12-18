"""The dome airlock's pier and the start sub docked at it: the door at her door's height, the way up it walkable, and her
hull clear of the pier, the glass and the floor close in."""

import math

import pytest

import airlock_pier
import check_worldgen
import start_sub
import world_layers as layers

# The benchmark seed's first dome (tweaks-mod DomeCitySites.BENCHMARK): its centre and radius.
CENTRE, RADIUS = (637, -43, 127), 63.5
ROW_MIDDLE = layers.DOME_GRID_OFFSET[1] * 16 + 8


def benchmark_door() -> tuple[int, int, int]:
    """Where CitySphere.airlockDoorOf puts the benchmark dome's door: its pier leaves the glass on the west side."""
    offset = ROW_MIDDLE - layers.AIRLOCK_LATERAL - CENTRE[2]
    along = math.floor(math.sqrt(int(RADIUS) ** 2 - 1 - offset * offset))
    return CENTRE[0] - along - layers.AIRLOCK_PIER, CENTRE[1] + 1 + layers.AIRLOCK_RISE, CENTRE[2] + offset


def benchmark_world(door, out):
    """Solid cells round the benchmark dome: the basin's bottom, the glass shell and the pier, but the pier's inside."""
    pier = airlock_pier.cells(door, out)

    def solid(cell):
        kind = pier.get(cell)
        if kind is not None:
            return kind != airlock_pier.INSIDE
        return cell[1] <= layers.BASIN_SEABED_Y or RADIUS - 1.5 < math.dist(cell, CENTRE) <= RADIUS

    return solid


def test_the_door_is_at_a_docked_subs_door_height_over_the_basin_floor():
    keel = min(y for (_, y, _), block in start_sub.launched_blocks().items() if block != "minecraft:air")
    assert start_sub.door_cells()[0][1] - keel == layers.SUB_DOOR_OVER_KEEL
    door = benchmark_door()
    assert door[1] == layers.AIRLOCK_DOOR_Y
    assert door[1] - layers.SUB_DOOR_OVER_KEEL - layers.DOCK_CLEARANCE == layers.BASIN_SEABED_Y + 1


def test_the_benchmark_door_is_where_the_dome_city_plans_the_pier_from():
    door = benchmark_door()
    mouth = (door[0] + layers.AIRLOCK_PIER, door[1] - layers.AIRLOCK_RISE, door[2])
    assert mouth == (576, -42, 114), "tweaks-mod DomeCitySites.BENCHMARK"


def test_the_start_sub_docks_level_with_the_door_close_in_with_her_fins_either_side_of_the_pier():
    door = benchmark_door()
    out = airlock_pier.out_of(CENTRE[::2], door)
    assert out == (-1, 0)
    gap = airlock_pier.berth_gap(door, out, benchmark_world(door, out))
    assert gap is not None and gap <= check_worldgen.MAX_BERTH_GAP
    pier = {(x, z) for (x, _, z) in airlock_pier.cells(door, out)}
    fins = airlock_pier.sub_hull(start_sub.fins())
    alongside = [cell for cell in airlock_pier.berthed(door, out, gap, fins) if (cell[0], cell[2]) in pier]
    assert not alongside, "a fin lies over or under the pier"


def test_the_old_bow_planes_kept_her_three_blocks_further_out(monkeypatch):
    door = benchmark_door()
    out = airlock_pier.out_of(CENTRE[::2], door)
    world = benchmark_world(door, out)
    now = airlock_pier.berth_gap(door, out, world)
    monkeypatch.setattr(start_sub, "BOW_TRAIL", 4)
    assert airlock_pier.berth_gap(door, out, world) == now + 3


@pytest.mark.parametrize("along", range(-airlock_pier.VESTIBULE, layers.AIRLOCK_PIER))
def test_the_way_from_the_dome_to_the_door_is_one_step_at_a_time_with_room_for_a_head(along):
    here, there = airlock_pier.floor_at(along), airlock_pier.floor_at(along + 1)
    assert 0 <= there - here <= 1
    roof = next(up for up in range(here + 1, 20) if airlock_pier.kind_at(along, 0, up) != airlock_pier.INSIDE)
    # A player on the next step is still partly under this roof: feet on the step, 1.8 tall.
    assert roof - (there + 1) >= 2


def test_the_landing_is_raised_over_open_water_and_the_head_stands_on_the_floor():
    rise, length = layers.AIRLOCK_RISE, layers.AIRLOCK_PIER
    for along in range(rise + 1, length):
        assert all(airlock_pier.kind_at(along, across, up) is None for across in (-1, 0, 1) for up in range(rise))
    assert all(airlock_pier.kind_at(length, 0, up) == airlock_pier.SUPPORT for up in range(rise))
    assert [airlock_pier.kind_at(length, 0, up) for up in (rise + 1, rise + 2)] == [airlock_pier.DOOR, airlock_pier.DOOR]
    assert all(airlock_pier.kind_at(length + 1, 0, up) == airlock_pier.LADDER for up in range(rise + 1))


def test_the_cache_is_in_the_landings_wall():
    assert layers.AIRLOCK_RISE < layers.AIRLOCK_PIER - airlock_pier.CACHE_DEPTH
    door = benchmark_door()
    cache = airlock_pier.cache_cell(door, (-1, 0))
    assert airlock_pier.cells(door, (-1, 0))[cache] == airlock_pier.FRAME


def test_the_lights_sit_on_the_roof_so_breaking_one_opens_nothing_to_the_sea():
    lights = [(along, up) for along in range(-airlock_pier.VESTIBULE, layers.AIRLOCK_PIER + 1) for up in range(20)
              if airlock_pier.kind_at(along, 0, up) == airlock_pier.LIGHT]
    assert len(lights) == 3
    for along, up in lights:
        assert airlock_pier.kind_at(along, 0, up - 1) == airlock_pier.FRAME
    assert airlock_pier.LIGHT not in airlock_pier.SEALING


def test_the_cache_and_the_terminal_over_it_have_frame_behind_them():
    door = benchmark_door()
    out = (-1, 0)
    pier = airlock_pier.cells(door, out)
    cache = airlock_pier.cache_cell(door, out)
    side = (-out[1], out[0])
    for up in (0, 1):
        behind = (cache[0] + side[0], cache[1] + up, cache[2] + side[1])
        assert pier[behind] == airlock_pier.FRAME


def test_the_tweaks_mods_copy_of_the_blueprint_is_this_one():
    assert airlock_pier.FIXTURE.read_text(encoding="utf-8") == airlock_pier.fixture_text(), \
        "the pier changed: python3 tools/airlock_pier.py rewrites the fixture DomeCityWalkTest walks in from"


def test_the_sub_reaches_as_far_from_her_door_as_the_layers_say():
    hull = airlock_pier.sub_hull()
    xs, ys, zs = (sorted({cell[axis] for cell in hull}) for axis in range(3))
    assert (xs[-1], -xs[0]) == (layers.SUB_FORE, layers.SUB_AFT)
    assert (-zs[0], zs[-1]) == (layers.SUB_PORT, layers.SUB_STARBOARD)
    assert (-ys[0], ys[-1]) == (layers.SUB_DOOR_OVER_KEEL, layers.SUB_TOP)


def test_worldgen_keeps_every_cell_the_berth_check_looks_at_in_the_berth():
    door = benchmark_door()
    out = airlock_pier.out_of(CENTRE[::2], door)
    bow = (-out[1], out[0])
    reach = layers.DOCK_CLEARANCE
    assert airlock_pier.GAP_MIN <= layers.BERTH_GAP_MIN and check_worldgen.MAX_BERTH_GAP == layers.BERTH_GAP_MAX
    cells = [cell for gap in range(layers.BERTH_GAP_MIN, layers.BERTH_GAP_MAX + 1)
             for cell in airlock_pier.berthed(door, out, gap, airlock_pier.sub_hull())]
    along = [(x - door[0]) * out[0] + (z - door[2]) * out[1] for x, _, z in cells]
    across = [(x - door[0]) * bow[0] + (z - door[2]) * bow[1] for x, _, z in cells]
    up = [y - door[1] for _, y, _ in cells]
    assert (min(along) - reach, max(along) + reach) == (layers.BERTH_NEAR, layers.BERTH_FAR)
    assert (min(across) - reach, max(across) + reach) == (layers.BERTH_AFT, layers.BERTH_FORE)
    assert (min(up) - reach, max(up) + reach) == (layers.BERTH_BELOW, layers.BERTH_ABOVE)
    assert door[1] + layers.BERTH_BELOW == layers.BASIN_SEABED_Y + 1, "the berth stops at the sea floor"
