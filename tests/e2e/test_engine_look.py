"""The agent look's PPLOOK lines and the fair mode's PPFAIR lines: the ones the mod's JUnit test pins, and hand made ones."""

import json
from pathlib import Path

import pytest

from e2e import look

FIXTURE = Path(__file__).parent / "fixtures" / "pplook_lines.log"
PLAYER = "Agent1"
LEGEND = {"a": "air", "w": "water", "s": "solid", "d": "shut door or openable", "c": "climbable", "x": "danger", "?": "unloaded"}


def look_line(rows_by_dy, radius=1, frame="world", ship=None, feet=(0, 0, 0), notable=(), player=PLAYER):
    body = {"tick": 1, "player": player, "frame": frame, "ship": ship, "feet": list(feet), "eye_in_water": False, "radius": radius,
            "layers": [{"dy": dy, "rows": rows} for dy, rows in rows_by_dy.items()], "legend": LEGEND,
            "notable": [{"id": block, "at": list(at)} for block, at in notable]}
    return f"[19:00:00.000] [Server thread/INFO]: PPLOOK {json.dumps(body, separators=(',', ':'))}"


def flat(radius, char="a"):
    width = 2 * radius + 1
    return {dy: [char * width] * width for dy in range(-radius, radius + 1)}


def test_the_lines_the_mod_writes_are_read_back_field_by_field():
    world, ship = look.parse_looks(FIXTURE.read_text())
    assert (world.tick, world.player, world.frame, world.feet, world.radius) == (2400, "Agent1", "world", (4, -14, 0), 1)
    assert world.ship is None and not world.on_ship and world.ship_pos == ()
    assert world.named("minecraft:lectern") == [(5, -14, 1)]
    assert ship.on_ship and ship.ship == "aa0a925d-9ebf-4688-aecb-63d15d28c25e"
    assert ship.ship_pos == (1012.5, -90.0, 2001.5) and ship.ship_quat == (0.0, 0.0, 0.0, 1.0)
    assert ship.eye_in_water and ship.legend == LEGEND


def test_the_fair_line_the_mod_writes_is_read_back():
    refusals = look.parse_refusals(FIXTURE.read_text())
    assert refusals == [look.Refusal(2600, "Agent1", "gamemode creative")]


def test_offsets_index_dy_then_dz_then_dx():
    layers = {-1: ["sss", "sss", "sss"], 0: ["abc", "def", "ghi"], 1: ["aaa", "aaa", "aaa"]}
    read = look.parse_looks(look_line(layers))[0]
    assert read.offset(-1, 0, -1) == "a"
    assert read.offset(1, 0, -1) == "c"
    assert read.offset(-1, 0, 1) == "g"
    assert read.offset(0, 0, 0) == "e"
    assert read.offset(0, -1, 0) == "s"
    with pytest.raises(IndexError):
        read.offset(2, 0, 0)


def test_a_cell_in_the_frame_is_found_from_the_feet_and_outside_the_grid_is_unloaded():
    layers = flat(1)
    layers[0] = ["aaa", "aaa", "aad"]
    read = look.parse_looks(look_line(layers, feet=(1000, 40, 2000)))[0]
    assert read.cell((1001, 40, 2001)) == "d"
    assert read.cell((1000, 40, 2000)) == "a"
    assert read.cell((1003, 40, 2000)) == "?"


def test_the_grid_shape_is_judged_against_the_radius_and_the_legend():
    assert look.judge_grid(look.parse_looks(look_line(flat(2), radius=2))[0])[0]
    short = look.parse_looks(look_line({0: ["aaa"] * 3}, radius=1))[0]
    ok, why = look.judge_grid(short)
    assert not ok and "layers" in why
    stray = flat(1)
    stray[0] = ["aaa", "aZa", "aaa"]
    ok, why = look.judge_grid(look.parse_looks(look_line(stray))[0])
    assert not ok and "Z" in why


def test_cells_and_notables_are_judged_in_the_looks_frame():
    layers = flat(1)
    layers[0] = ["aaa", "aaa", "aas"]
    read = look.parse_looks(look_line(layers, notable=[("minecraft:red_bed", (1, 0, 1))]))[0]
    assert look.judge_cells(read, [(0, 0, 0), (-1, 0, 0)], look.AIR)[0]
    ok, why = look.judge_cells(read, [(0, 0, 0), (1, 0, 1)], look.AIR)
    assert not ok and "(1, 0, 1)" in why
    assert look.judge_notable(read, "minecraft:red_bed", (1, 0, 1))[0]
    ok, why = look.judge_notable(read, "minecraft:red_bed", (2, 0, 1))
    assert not ok and "(1, 0, 1)" in why
    assert not look.judge_notable(read, "minecraft:lectern", (1, 0, 1))[0]


def test_the_frame_must_agree_with_the_ship():
    world = look.parse_looks(look_line(flat(1)))[0]
    assert look.judge_frame(world, look.WORLD)[0]
    assert not look.judge_frame(world, look.SHIP)[0]
    ship = look.parse_looks(look_line(flat(1), frame="ship", ship={"id": "abc", "pose": {"pos": [0, 0, 0], "quat": [0, 0, 0, 1]}}))[0]
    assert look.judge_frame(ship, look.SHIP) == (True, "frame ship of ship abc")
    assert not look.judge_frame(ship, look.WORLD)[0]
    lying = look.parse_looks(look_line(flat(1), frame="ship"))[0]
    assert not look.judge_frame(lying, look.SHIP)[0]


def test_other_lines_and_other_players_are_left_out():
    log = "\n".join(["[19:00:00.000] [Server thread/INFO]: PPRESCUE {\"tick\":1}", "PPLOOK not json at all",
                     look_line(flat(1), player="Someone"), look_line(flat(1))])
    assert len(look.parse_looks(log)) == 2
    assert [read.player for read in look.parse_looks(log, PLAYER)] == [PLAYER]


def test_a_cancelled_command_is_matched_with_or_without_its_slash():
    log = '[19:00:00.000] [Server thread/INFO]: PPFAIR {"tick":5,"player":"Agent1","command":"tag @s add x"}\nPPFAIR {"tick":6,"player":"Other","command":"op x"}'
    refusals = look.parse_refusals(log, PLAYER)
    assert look.judge_cancelled(refusals, "/tag @s add x")[0]
    assert look.judge_cancelled(refusals, "tag @s add x")[0]
    ok, why = look.judge_cancelled(refusals, "/op x")
    assert not ok and "tag @s add x" in why
    assert not look.judge_cancelled([], "/tag @s add x")[0]
