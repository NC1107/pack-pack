"""The milestones run's helpers: the view angles, the inventory slot pixels, the quest file reader and the entry point."""

import json
import math
from pathlib import Path

import pytest

import build_quests
import e2e_run
import start_sub
from e2e import milestones


def test_the_view_angles_put_the_crosshair_on_the_point():
    assert milestones.yaw_pitch((0, 0, 0), (0, 0, 5)) == (0.0, -0.0)
    yaw, pitch = milestones.yaw_pitch((0, 0, 0), (-5, 0, 0))
    assert math.isclose(yaw, 90.0) and math.isclose(pitch, 0.0, abs_tol=1e-9)
    yaw, _ = milestones.yaw_pitch((0, 0, 0), (5, 0, 0))
    assert math.isclose(yaw, -90.0)
    _, down = milestones.yaw_pitch((0, 1.62, 0), (1, 0.5, 0))
    assert 40 < down < 55
    _, up = milestones.yaw_pitch((0, 0, 0), (5, 5, 0))
    assert math.isclose(up, -45.0)


def test_the_hotbar_and_inventory_slots_sit_where_the_survival_screen_draws_them():
    assert milestones.slot_pixel(0) == (498, 496)
    assert milestones.slot_pixel(8) == (498 + 8 * 36, 496)
    assert milestones.slot_pixel(9) == (498, 2 * (97 + 84 + 9))
    assert milestones.slot_pixel(27) == (498, 2 * (97 + 84 + 36 + 9))


def test_the_completed_quests_are_read_from_a_team_data_file():
    text = """{
\tversion: 13
\tstarted: { "AAAAAAAAAAAAAAAA": 1L, "BBBBBBBBBBBBBBBB": 2L }
\tcompleted: { "BBBBBBBBBBBBBBBB": 3L
\t\t"CCCCCCCCCCCCCCCC": 4L }
}"""
    assert milestones.completed_quests(text) == {"BBBBBBBBBBBBBBBB", "CCCCCCCCCCCCCCCC"}
    assert milestones.completed_quests("{ version: 13 }") == set()


def test_a_quest_is_found_by_the_id_the_book_builder_gives_it():
    assert milestones.quest_id("keycard") == build_quests.object_id("chapter_1", "keycard")
    assert milestones.quest_id("dome") != milestones.quest_id("voyage")


def test_the_action_bar_is_measured_by_its_reach_right_of_the_middle_and_not_by_the_chat(tmp_path):
    from PIL import Image, ImageDraw
    frame = Image.new("RGB", (1280, 720), (20, 30, 20))
    draw = ImageDraw.Draw(frame)
    draw.rectangle((8, 552, 640, 640), fill=(255, 255, 255))
    path = tmp_path / "chat-only.png"
    frame.save(path)
    assert milestones.action_bar_width(path) is None
    draw.rectangle((400, 579, 880, 591), fill=(255, 255, 255))
    path = tmp_path / "with-bar.png"
    frame.save(path)
    assert milestones.action_bar_width(path) == 2 * (880 - 640)


def test_the_milestones_run_is_an_entry_point_with_the_tiers_options():
    args = e2e_run.build_parser().parse_args(["milestones", "--skip-voyage", "--route", "straight"])
    assert args.handler is e2e_run.milestones_command
    assert args.skip_voyage and args.route == "straight"


LANG = Path(__file__).resolve().parents[2] / "tools/tweaks-mod/src/main/resources/assets/packpack_tweaks/lang/en_us.json"


def test_the_texts_the_run_looks_for_are_the_ones_the_mod_shows():
    lang = json.loads(LANG.read_text(encoding="utf-8"))
    assert milestones.LOCKED_TEXT == lang["message.packpack_tweaks.airlock.locked"]
    assert milestones.HOLD_TEXT == lang["message.packpack_tweaks.airlock.hold"]
    assert lang["message.packpack_tweaks.computer.cooldown"].replace("%1$s", "{seconds}") == milestones.COOLING_TEXT


def test_a_message_width_is_the_fonts_advances_at_the_gui_scale():
    # Measured in live frames of the action bar (final4 run): 486, 618 and 514 px of ink for these lines.
    assert milestones.message_width_px(milestones.LOCKED_TEXT) == 490
    assert milestones.message_width_px(milestones.HOLD_TEXT) == 624
    assert milestones.message_width_px(milestones.COOLING_TEXT.format(seconds=29)) == 518


def test_the_live_frames_widths_match_their_own_text_and_no_other():
    frames = {milestones.LOCKED_TEXT: 486, milestones.HOLD_TEXT: 618, milestones.COOLING_TEXT.format(seconds=29): 514}
    for text, measured in frames.items():
        assert milestones.width_is_of_text(measured, text)
        for other in frames:
            if other != text:
                assert not milestones.width_is_of_text(measured, other), f"{measured} px passes as {other!r}"


def test_the_hold_message_cannot_pass_for_the_locked_one_and_back():
    locked, hold = milestones.message_width_px(milestones.LOCKED_TEXT), milestones.message_width_px(milestones.HOLD_TEXT)
    assert hold - locked > 2 * milestones.INK_SHORTFALL_MAX_PX
    assert not milestones.width_is_of_text(hold - 4, milestones.LOCKED_TEXT)
    assert not milestones.width_is_of_text(locked - 4, milestones.HOLD_TEXT)


def test_a_line_wider_than_its_text_does_not_pass():
    text = milestones.LOCKED_TEXT
    assert not milestones.width_is_of_text(milestones.message_width_px(text) + 2, text)
    assert not milestones.width_is_of_text(milestones.message_width_px(text) - milestones.INK_SHORTFALL_MAX_PX - 2, text)


def _upright(cells, feet):
    x, y, z = feet
    air = milestones.AIR
    return cells.get(feet) == air and cells.get((x, y + 1, z)) == air and cells.get((x, y - 1, z), air) != air


@pytest.mark.parametrize("name", ["battery", "computer"])
def test_the_relic_blocks_are_clicked_from_a_cell_a_player_can_stand_upright_in(name):
    cells = start_sub.blocks()
    target = start_sub.named_blocks()[name]
    spot = milestones.standing_cell(target, cells)
    assert _upright(cells, spot)
    assert abs(spot[0] - target[0]) + abs(spot[2] - target[2]) == 1 and spot[1] == target[1]


@pytest.mark.parametrize("name", ["battery", "computer"])
def test_a_player_can_walk_from_the_spawn_to_the_relic_blocks(name):
    cells = start_sub.blocks()
    goal = milestones.standing_cell(start_sub.named_blocks()[name], cells)

    def fits(feet):
        x, y, z = feet
        floor = cells.get((x, y - 1, z), milestones.AIR)
        on_stairs = "stairs" in cells.get(feet, "")
        return (cells.get(feet) == milestones.AIR or on_stairs) and cells.get((x, y + 1, z)) == milestones.AIR \
            and (floor != milestones.AIR or on_stairs)

    reached, frontier = {start_sub.SPAWN_REL}, [start_sub.SPAWN_REL]
    while frontier:
        x, y, z = frontier.pop()
        for dx, dz in milestones.DIRECTIONS.values():
            for dy in (-1, 0, 1):
                step = (x + dx, y + dy, z + dz)
                if step not in reached and fits(step):
                    reached.add(step)
                    frontier.append(step)
    assert goal in reached


def test_a_cell_under_a_low_ceiling_or_inside_a_block_is_not_stood_in():
    air, stone = milestones.AIR, "minecraft:stone"
    cells = {(x, y, z): air for x in range(-1, 2) for y in range(0, 2) for z in range(-1, 2)}
    cells |= {(x, -1, z): stone for x in range(-1, 2) for z in range(-1, 2)}
    cells[(0, 0, 0)] = stone
    cells[(-1, 1, 0)] = stone
    cells[(1, 0, 0)] = stone
    assert milestones.standing_cell((0, 0, 0), cells) == (0, 0, -1)
    cells[(0, 0, -1)] = stone
    cells[(0, 1, 1)] = stone
    with pytest.raises(LookupError):
        milestones.standing_cell((0, 0, 0), cells)


def test_the_air_of_every_carried_backtank_counts():
    def tank(slot, air):
        return f'{{Slot: {slot}b, id: "create:copper_backtank", count: 1, components: {{"create:banktank_air": {air}}}}}'

    helmet = '{Slot: 0b, id: "create:copper_diving_helmet", count: 1}'
    full = f"[{helmet}, {tank(6, 300)}, {tank(9, 300)}]"
    breathed = f"[{helmet}, {tank(6, 271)}, {tank(9, 300)}]"
    assert milestones.carried_backtank_air(full) == 600
    assert milestones.carried_backtank_air(breathed) == 571
    assert milestones.carried_backtank_air(f"[{helmet}]") is None
