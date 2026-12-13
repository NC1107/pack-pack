import json
import math
from pathlib import Path

from PIL import Image

import loading_fish
import title_art
from e2e import title_screens

REPO = Path(__file__).resolve().parents[2]
MENU = REPO / "pack" / "global_packs" / "required_resources" / "pack-pack-menu"
TITLE = MENU / "assets" / "minecraft" / "textures" / "gui" / "title"


def test_a_face_is_the_centre_square_of_the_frame_at_the_face_size(tmp_path):
    frame = Image.new("RGB", (1920, 1080), (255, 0, 0))
    frame.paste((0, 0, 255), (420, 0, 1500, 1080))
    frame.save(tmp_path / "frame.png")
    face = Image.open(title_screens.square(tmp_path / "frame.png", tmp_path / "face.png"))
    assert face.size == (title_screens.FACE, title_screens.FACE)
    assert face.getpixel((0, 0)) == (0, 0, 255)
    assert face.getpixel((title_screens.FACE - 1, 500)) == (0, 0, 255)


def test_the_school_is_put_ahead_of_the_camera_whichever_way_it_faces():
    assert all(math.isclose(a, b, abs_tol=1e-9) for a, b in zip(title_screens.rotate(0, 6, 0.0), (0, 6), strict=True))
    assert all(math.isclose(a, b, abs_tol=1e-9) for a, b in zip(title_screens.rotate(0, 6, 90.0), (-6, 0), strict=True))
    assert all(math.isclose(a, b, abs_tol=1e-9) for a, b in zip(title_screens.rotate(2, 0, 0.0), (2, 0), strict=True))


def test_the_faces_turn_the_camera_the_way_vanilla_panoramas_are_laid_out():
    assert title_screens.FACES == ((0.0, 0.0), (90.0, 0.0), (180.0, 0.0), (-90.0, 0.0), (0.0, -90.0), (0.0, 90.0))


def test_the_menu_pack_is_a_1_21_1_resource_pack_with_the_title_art():
    meta = json.loads((MENU / "pack.mcmeta").read_text())
    assert meta["pack"]["pack_format"] == 34
    assert Image.open(TITLE / "minecraft.png").size == (1024, 256)
    assert Image.open(TITLE / "edition.png").size == (512, 64)
    for index in range(6):
        assert Image.open(TITLE / "background" / f"panorama_{index}.png").size == (1024, 1024)


def test_the_splashes_are_short_enough_to_read_on_the_title():
    lines = (MENU / "assets" / "minecraft" / "texts" / "splashes.txt").read_text("utf-8").splitlines()
    assert len(lines) >= 30
    assert len(set(lines)) == len(lines)
    assert all(line and len(line) <= 36 and "—" not in line for line in lines)


def test_the_edition_line_keeps_a_gap_below_the_logo():
    edition_top = Image.open(TITLE / "edition.png").getchannel("A").getbbox()[1]
    logo_bottom = Image.open(TITLE / "minecraft.png").getchannel("A").getbbox()[3]
    assert (title_art.EDITION_TOP_ROW + edition_top) - logo_bottom >= title_art.EDITION_GAP > 0


def test_the_loading_fish_is_a_sheet_of_frames_shaped_like_the_fox_it_replaces():
    """fmlearlywindow draws the fox's 28 frames, each twice as wide as tall; the fish is drawn into the same box."""
    sheet = Image.open(loading_fish.SHEET)
    width, height = loading_fish.FRAME_SIZE
    assert sheet.size == (width, height * loading_fish.FRAMES) and width == 2 * height
    frames = [sheet.crop((0, i * height, width, (i + 1) * height)).tobytes() for i in range(loading_fish.FRAMES)]
    assert len(set(frames)) == loading_fish.FRAMES, "every frame of the loop moves"
    assert sheet.tobytes() == loading_fish.sheet().tobytes(), "the committed sheet is the script's output"
