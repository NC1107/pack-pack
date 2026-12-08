"""New worlds start on Hard exactly once, and the shark tags the tweaks mod's SharkFight reads are consistent."""

import json

import build_worldgen as wg


def functions_of(tmp_path, monkeypatch):
    monkeypatch.setattr(wg, "DATAPACK", tmp_path)
    wg.write_start_functions()
    return tmp_path / "data/packpack/function"


def test_a_world_without_a_start_gets_hard_once(tmp_path, monkeypatch):
    functions = functions_of(tmp_path, monkeypatch)
    settle = (functions / "settle_difficulty.mcfunction").read_text().splitlines()
    assert settle[0].endswith("unless data storage packpack:start built run difficulty hard")
    assert "unless data storage packpack:world difficulty_settled" in settle[0]
    assert settle[1] == "data modify storage packpack:world difficulty_settled set value 1b"


def test_the_difficulty_is_settled_before_the_start_can_be_built(tmp_path, monkeypatch):
    functions = functions_of(tmp_path, monkeypatch)
    tick = (functions / "start_tick.mcfunction").read_text().splitlines()
    assert tick[0] == ("execute unless data storage packpack:world difficulty_settled"
                       " run function packpack:settle_difficulty")


def test_the_hunters_are_sharks_and_the_neutral_ones_are_left_out(tmp_path, monkeypatch):
    monkeypatch.setattr(wg, "DATAPACK", tmp_path)
    wg.write_entity_tags()
    tags = tmp_path / "data/packpack/tags/entity_type"
    sharks = set(json.loads((tags / "sharks.json").read_text())["values"])
    hunters = set(json.loads((tags / "shark_hunters.json").read_text())["values"])
    assert hunters <= sharks
    assert {"hybrid_aquatic:great_white_shark", "hybrid_aquatic:bull_shark"} <= hunters
    assert not hunters & {"hybrid_aquatic:hammerhead_shark", "hybrid_aquatic:basking_shark",
                          "hybrid_aquatic:whale_shark"}
    assert {"hybrid_aquatic:hammerhead_shark", "hybrid_aquatic:whale_shark"} <= sharks
