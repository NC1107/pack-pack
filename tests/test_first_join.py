"""The cover a player has between joining a new world and being placed in the start must end where the datapack's placement does."""

import re
from pathlib import Path

import build_worldgen as wg
import start_sub as sub
import world_layers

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


LOST_SUB = ROOT / "tools/tweaks-mod/src/main/java/dev/nc1107/packpack/LostSub.java"


def test_a_new_player_gets_their_own_kit_once_after_the_tag_that_keeps_it_from_repeating(tmp_path, monkeypatch):
    monkeypatch.setattr(wg, "DATAPACK", tmp_path)
    wg.write_start_functions()
    placed = (tmp_path / "data/packpack/function/place_new_player.mcfunction").read_text().splitlines()
    assert placed.count("packpack kit") == 1
    assert placed.index("tag @s add packpack_started") < placed.index("packpack kit")
    assert not any(line.startswith(("give ", "item replace entity @s inventory", "item replace entity @s armor")) for line in placed)


def test_the_kit_the_mod_hands_out_is_the_one_the_start_sub_promises():
    java = re.search(r"String\[\] KIT = \{(.*?)\};", LOST_SUB.read_text(), re.S)[1]
    in_the_mod = re.findall(r'"([a-z_]+:[a-z_]+)"', java)
    assert in_the_mod == [item.split("[")[0] for item in sub.STARTER_KIT]
    assert f"KIT_BACKTANK_AIR = {sub.STARTER_KIT[-1].split('=')[1].rstrip(']')}" not in LOST_SUB.read_text()
    assert sub.STARTER_KIT[-1].endswith(f"={world_layers.BACKTANK_HALF_AIR}]")
    assert "KIT_BACKTANK_AIR = WorldLayers.BACKTANK_HALF_AIR" in LOST_SUB.read_text()
