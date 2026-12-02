"""The cover a player has between joining a new world and being placed in the start must end where the datapack's placement does."""

import re
from pathlib import Path

import build_worldgen as wg

ROOT = Path(__file__).resolve().parents[1]
GRACE = ROOT / "tools/tweaks-mod/src/main/java/dev/nc1107/packpack/NewWorldGrace.java"


def test_the_tag_the_cover_waits_for_is_the_one_the_placement_function_writes(tmp_path, monkeypatch):
    monkeypatch.setattr(wg, "DATAPACK", tmp_path)
    wg.write_start_functions()
    placed = (tmp_path / "data/packpack/function/place_new_player.mcfunction").read_text().splitlines()
    tag = re.search(r'PLACED_TAG = "([^"]+)"', GRACE.read_text())[1]
    assert f"tag @s add {tag}" in placed


def test_a_new_player_is_placed_by_the_tick_function_only_once_the_start_is_built(tmp_path, monkeypatch):
    """So until then the cover is all the player has, and the build must not be skipped for a player already in the world."""
    monkeypatch.setattr(wg, "DATAPACK", tmp_path)
    wg.write_start_functions()
    ticked = (tmp_path / "data/packpack/function/start_tick.mcfunction").read_text()
    assert "execute if data storage packpack:start built as @a[tag=!packpack_started] run function packpack:place_new_player" in ticked
