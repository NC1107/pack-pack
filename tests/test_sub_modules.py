"""The modules the Council sells for the sub: the hull searchlight and the cargo winch.

What a server and a client do with them is the e2e scenarios' (sub.searchlight, sub.cargo_winch); this holds what the repo's
own files must say about them: the assets are all there, the deep rating, the shop entry and the beam that is never saved.
"""

import json
import re
from pathlib import Path

import pytest

import hull_model
import test_council as council
import world_layers

ROOT = Path(__file__).resolve().parents[1]
MOD = ROOT / "tools/tweaks-mod/src/main"
JAVA = MOD / "java/dev/nc1107/packpack"
ASSETS = MOD / "resources/assets/packpack_tweaks"
DATA = MOD / "resources/data/packpack_tweaks"
LANG = json.loads((ASSETS / "lang/en_us.json").read_text())
TAB = (JAVA / "TabOrder.java").read_text()
RULES = council.RULES

def ware(key: str) -> re.Match:
    found = re.search(rf'new Ware\("{key}", "([^"]+)", (\d+), (\d+), (\d+), Kind\.(\w+), (\w+), new Part\("([^"]+)", (\d+)\)\)', RULES)
    assert found, f"no fabricator ware {key} with a part"
    return found


def models_of(block: str) -> set[str]:
    """The models a block's blockstate uses, as paths under models/ without the extension."""
    states = json.loads((ASSETS / f"blockstates/{block}.json").read_text())
    return {v["model"].split(":", 1)[1] for v in states["variants"].values()}


def textures_of(model: str) -> set[str]:
    data = json.loads((ASSETS / f"models/{model}.json").read_text())
    found = {t.split(":", 1)[1] for t in data.get("textures", {}).values() if not t.startswith("#")}
    parent = data.get("parent", "")
    return found | (textures_of(parent.split(":", 1)[1]) if parent.startswith("packpack_tweaks:") else set())


@pytest.mark.parametrize("block", ["hull_searchlight", "cargo_winch"])
def test_every_model_and_texture_a_module_names_is_in_the_mod(block):
    models = models_of(block)
    assert models
    for model in models:
        assert (ASSETS / f"models/{model}.json").is_file(), model
        for texture in textures_of(model):
            assert (ASSETS / f"textures/{texture}.png").is_file(), texture
    assert json.loads((ASSETS / f"models/item/{block}.json").read_text())["parent"] == f"packpack_tweaks:block/{block}"
    assert f'"{block}"' in TAB
    assert f"block.packpack_tweaks.{block}" in LANG


@pytest.mark.parametrize("block", ["hull_searchlight", "cargo_winch"])
def test_a_module_drops_itself(block):
    table = json.loads((DATA / f"loot_table/blocks/{block}.json").read_text())
    assert table["pools"][0]["entries"][0]["name"] == f"packpack_tweaks:{block}"
    assert f"packpack_tweaks:{block}" in json.loads((MOD / "resources/data/minecraft/tags/block/mineable/pickaxe.json").read_text())["values"]
    assert json.loads((DATA / f"physics_block_properties/{block}.json").read_text())["properties"]["sable:mass"] < 1.0


def test_every_text_the_searchlight_shows_is_in_the_lang_file():
    source = (JAVA / "HullSearchlight.java").read_text()
    tooltips = re.search(r'for \(String key : List\.of\(([^)]*)\)\)', source)[1]
    keys = {f"item.packpack_tweaks.hull_searchlight.tooltip.{part}" for part in re.findall(r'"(\w+)"', tooltips)}
    keys |= {f"message.packpack_tweaks.searchlight.{state}" for state in ("on", "off")}
    assert len(keys) == 5 and keys <= set(LANG), sorted(keys - set(LANG))
    assert not any(ch in LANG[k] for k in keys for ch in "\u2014!"), "no em dash and no exclamation mark in what the lamp says"


@pytest.mark.parametrize("block", ["hull_searchlight", "cargo_winch"])
def test_a_module_on_the_hull_is_rated_for_the_deep_like_the_hull(block):
    """Deep Seas rates every block in the shell: a lamp without a row capped the whole hull at its default 217 m in the headless run,
    and a winch set on the outside of the hull instead of the inside would do the same."""
    rated = json.loads((ROOT / "pack/config/submarine_hull.json").read_text())
    assert rated[f"packpack_tweaks:{block}"]["maxWaterDepth"] == world_layers.HULL_RATING_METRES
    assert hull_model.RATED[f"packpack_tweaks:{block}"] == world_layers.HULL_RATING_METRES
    mass = json.loads((DATA / f"physics_block_properties/{block}.json").read_text())["properties"]["sable:mass"]
    assert hull_model.LIGHT_MASS[f"packpack_tweaks:{block}"] == mass


def test_the_beam_is_never_saved_and_the_client_has_a_light_for_it():
    source = (JAVA / "HullSearchlight.java").read_text()
    assert re.search(r'"searchlight_beam",\s*\(\) -> EntityType\.Builder[^;]*\.noSave\(\)', source, re.S)
    light = json.loads((ASSETS / "dynamiclights/entity/searchlight_beam.json").read_text())
    assert light["match"]["type"] == "packpack_tweaks:searchlight_beam" and light["luminance"] >= 14
    assert "NoopRenderer" in (JAVA / "SearchlightClient.java").read_text()


def test_the_searchlight_is_sold_for_coins_and_a_steam_part():
    item, count, price, limit, kind, tier, part, part_count = ware("searchlight").groups()
    assert item == "packpack_tweaks:hull_searchlight" and kind == "PLAIN" and tier == "STEAM"
    name = part.split(":", 1)[1]
    assert part.startswith("gtceu:") and council.GT_TIER[name] <= 1, "a part of a tier the ware's own advancement proves"
    assert int(count) == 1 and 25 <= int(price) <= 300 and int(limit) >= 1 and int(part_count) >= 1
    assert int(price) > max(q.coins for q in council.bq.CHAPTER1 + council.bq.STEAM), "dearer than anything the story pays"


def test_every_text_the_winch_shows_is_in_the_lang_file():
    source = (JAVA / "CargoWinch.java").read_text()
    keys = set(re.findall(r'"(item\.packpack_tweaks\.cargo_winch\.tooltip\.\w+)"', source)) | {f"message.packpack_tweaks.winch.{state}" for state in ("on", "off")}
    assert len(keys) == 5 and keys <= set(LANG), sorted(keys - set(LANG))
    assert not any(ch in LANG[k] for k in keys for ch in "\u2014!"), "no em dash and no exclamation mark in what the winch says"
    numbers = LANG["item.packpack_tweaks.cargo_winch.tooltip.reels"]
    assert all(f"%{n}$s" in numbers for n in (1, 2, 3)), "the tooltip is given the range, the width and the speed"


def test_the_winch_reels_only_loose_items_and_never_reads_a_container():
    """No container, grave or player is read from or moved: the zone is a search for item entities, and one set aside for a player is skipped."""
    source = (JAVA / "CargoWinchBlockEntity.java").read_text()
    assert "getEntitiesOfClass(ItemEntity.class" in source
    assert "getTarget() != null" in source
    assert "extractItem" not in source and "Player" not in source.replace("player", "")
    assert source.count("insertItemStacked(hold, rest, false)") == 1 and "item.setItem(rest)" in source and "item.discard()" in source


def test_the_winch_is_sold_for_coins_and_an_lv_part():
    item, count, price, limit, kind, tier, part, part_count = ware("winch").groups()
    assert item == "packpack_tweaks:cargo_winch" and kind == "PLAIN" and tier == "LV"
    assert part.startswith("gtceu:") and council.GT_TIER[part.split(":", 1)[1]] <= 2, "a part of a tier the ware's own advancement proves"
    assert int(count) == 1 and 25 <= int(price) <= 300 and int(limit) >= 1 and int(part_count) >= 1
    assert int(price) > max(q.coins for q in council.bq.CHAPTER1 + council.bq.STEAM)
    assert int(price) > int(ware("searchlight")[3]), "the LV ware costs more than the steam one"


def test_the_winch_numbers_the_tooltip_gives_are_the_rules():
    rule = (JAVA / "WinchRule.java").read_text()
    far, radius = (float(re.search(rf"static final double {n} = ([\d.]+);", rule)[1]) for n in ("FAR", "RADIUS"))
    pulse, stacks = (int(re.search(rf"static final int {n} = (\d+);", rule)[1]) for n in ("PULSE_TICKS", "STACKS_PER_PULSE"))
    assert (int(far), int(radius), stacks * 20 // pulse) == (10, 3, 8)
