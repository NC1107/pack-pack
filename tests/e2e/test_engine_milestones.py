"""The milestones run's helpers: the view angles, the inventory slot pixels, the quest file reader and the entry point."""

import math

import build_quests
import e2e_run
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
