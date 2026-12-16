import numpy as np
from PIL import Image

from e2e import airlock, singleplayer
from e2e.result import Run

ORIGIN = [0, -9, 0]


def frame(tmp_path, box, grey):
    pixels = np.full((720, 1280), 20, np.uint8)
    x0, y0, x1, y1 = box
    pixels[y0:y1, x0:x1] = grey
    path = tmp_path / "frame.png"
    Image.fromarray(pixels).save(path)
    return path


def test_a_grey_button_is_told_from_the_panorama_and_from_a_button_with_text_in_the_patch(tmp_path):
    box = singleplayer.CREATE_NEW_WORLD[2]
    assert singleplayer.button_is_up(frame(tmp_path, box, 111), box)
    assert not singleplayer.button_is_up(frame(tmp_path, box, 20), box), "the dark panorama"
    assert not singleplayer.button_is_up(frame(tmp_path, box, 200), box), "something bright"
    noisy = np.full((720, 1280), 111, np.uint8)
    noisy[::2] = 60
    Image.fromarray(noisy).save(tmp_path / "noisy.png")
    assert not singleplayer.button_is_up(tmp_path / "noisy.png", box), "a patch with edges in it is not a flat button"


def saved(**changes):
    door = [airlock.door_box()[0][5], -42, airlock.door_box()[1][0]]
    world = {"spawn": ORIGIN, "storage": {"x": 0, "y": -9, "z": 0, "first_airlock": door},
             "player": {"Health": 20.0, "Pos": [0.5, -9.0, 0.5], "Tags": ["packpack_started"],
                        "Inventory": [{"Slot": 8, "id": "ftbquests:book"}]},
             "loose_items": {}}
    world.update(changes)
    return world, door


def verdicts(tmp_path, log, world):
    run = Run.start("singleplayer-test", run_root=tmp_path)
    singleplayer.check_world(run, log, world)
    return [c.passed for c in run.checks]


BUILT_THEN_JOINED = f"[x] {singleplayer.gamelog.START_BUILT}\n[x] {singleplayer.client.USERNAME} {singleplayer.client.JOINED}\n"


def test_a_world_where_the_player_lives_in_the_cabin_with_the_airlock_stored_passes(tmp_path):
    world, door = saved()
    log = f"[x] The first dome's airlock is at {door[0]}, {door[1]}, {door[2]}\n" + BUILT_THEN_JOINED
    assert verdicts(tmp_path, log, world) == [True] * 8


def test_a_player_the_crush_killed_fails_the_first_three_checks(tmp_path):
    world, door = saved(player={"Health": 0.0, "Pos": [0.5, -13.0, 0.5], "Tags": [], "Inventory": []})
    log = f"Helmsman {singleplayer.DEATH}\nThe first dome's airlock is at {door[0]}, {door[1]}, {door[2]}\n" + BUILT_THEN_JOINED
    assert verdicts(tmp_path, log, world) == [False, False, False, True, True, True, True, True]


def test_a_player_who_was_in_the_water_fails(tmp_path):
    world, door = saved()
    log = (f"The first dome's airlock is at {door[0]}, {door[1]}, {door[2]}\n{BUILT_THEN_JOINED}"
           f"[x] {singleplayer.client.USERNAME} {singleplayer.SWAM}\n")
    assert verdicts(tmp_path, log, world) == [True] * 5 + [False, True, True]


def test_a_start_full_of_broken_kelp_fails(tmp_path):
    world, door = saved(loose_items={"minecraft:kelp": 1400})
    log = f"The first dome's airlock is at {door[0]}, {door[1]}, {door[2]}\n" + BUILT_THEN_JOINED
    assert verdicts(tmp_path, log, world) == [True] * 6 + [False, True]


def test_a_start_sub_built_after_the_join_or_never_fails_the_last_check(tmp_path):
    world, door = saved()
    airlock_line = f"The first dome's airlock is at {door[0]}, {door[1]}, {door[2]}\n"
    joined_then_built = "".join(reversed(BUILT_THEN_JOINED.splitlines(keepends=True)))
    assert verdicts(tmp_path, airlock_line + joined_then_built, world)[-1] is False
    assert verdicts(tmp_path, airlock_line, world)[-1] is False


def test_a_spawn_that_moved_or_an_airlock_that_was_never_stored_fails(tmp_path):
    world, door = saved(spawn=[0, -12, 0])
    log = f"The first dome's airlock is at {door[0]}, {door[1]}, {door[2]}\n" + BUILT_THEN_JOINED
    assert verdicts(tmp_path, log, world)[4] is False
    world, _ = saved()
    del world["storage"]["first_airlock"]
    assert verdicts(tmp_path, log, world)[3] is False
    assert verdicts(tmp_path, "", saved()[0])[3] is False, "stored but never logged by this session"
