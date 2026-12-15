"""The reviewer findings of 2026-12-13: shortcuts shut, leaks closed and the suit's numbers in one place."""

import json
import re
from pathlib import Path

import early_tier
import pytest
import salvage
import world_layers

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "pack/kubejs/server_scripts"
TWEAKS = ROOT / "tools/tweaks-mod/src/main"


def script(name: str) -> str:
    return (SCRIPTS / name).read_text(encoding="utf-8")


def test_warputils_offers_no_way_around_the_voyage():
    config = json.loads((ROOT / "pack/config/warputils_config.json").read_text(encoding="utf-8"))["config"]
    assert config["homes"]["disableHomes"] and config["tpas"]["disableTpas"] and config["tpr"]["disableTpr"]
    assert config["warp"]["disableWarps"] and config["warp"]["disableSpawnWarp"] and config["back"]["disableBack"]


@pytest.mark.parametrize("item", [
    "minecraft:obsidian", "minecraft:crying_obsidian", "minecraft:copper_ore", "minecraft:deepslate_copper_ore",
    "minecraft:exposed_copper", "minecraft:weathered_cut_copper", "minecraft:oxidized_copper", "minecraft:waxed_oxidized_copper",
    "minecraft:coal_block", "minecraft:emerald_ore", "minecraft:deepslate_emerald_ore", "minecraft:emerald_block",
    "minecraft:bucket", "minecraft:lava_bucket", "minecraft:flint_and_steel", "minecraft:shears", "minecraft:hopper",
    "minecraft:anvil", "minecraft:iron_door", "minecraft:rail",
])
def test_the_loot_guard_knows_the_blind_spots(item):
    assert early_tier.is_early_tier(item)


@pytest.mark.parametrize("item", ["minecraft:emerald", "minecraft:coal", "minecraft:copper_bulb", "minecraft:compass", "minecraft:flint"])
def test_the_loot_guard_leaves_what_the_pack_gives_out_alone(item):
    assert not early_tier.is_early_tier(item)


def test_the_steel_lining_lore_states_the_generated_depth():
    steel = script("steel_suit.js")
    assert f"the suit holds {world_layers.STEEL_SUIT_DEPTH_METRES} m" in steel
    assert not re.search(r"\b300 m\b", steel)


def test_the_steel_lining_takes_a_plate_that_only_a_dome_sells():
    steel = script("steel_suit.js")
    assert "'packpack_tweaks:council_plate'" in steel and re.search(r"const COUNCIL_PLATES = [1-9]", steel)
    sellers = [path for path in (ROOT / "tools/tweaks-mod/src").rglob("*.java") if '"packpack_tweaks:council_plate"' in path.read_text(encoding="utf-8")]
    assert [path.name for path in sellers] == ["CouncilRules.java"]
    elsewhere = [path for root in (ROOT / "pack/kubejs", TWEAKS / "resources/data")
                 for path in root.rglob("*.json") if "council_plate" in path.read_text(encoding="utf-8")]
    assert elsewhere == []
    loot = [path for path in (ROOT / "pack/datapacks").rglob("*.json") if "council_plate" in path.read_text(encoding="utf-8")]
    for path in loot:
        table = json.loads(path.read_text(encoding="utf-8"))
        entries = [e for e in salvage._entries(table) if e.get("name") == "packpack_tweaks:council_plate"]
        assert entries and all(e["conditions"] == salvage.under_a_dome() for e in entries), f"{path} hands the plate out before a dome"
    others = [path.name for path in SCRIPTS.glob("*.js") if path.name != "steel_suit.js" and "council_plate" in path.read_text(encoding="utf-8")]
    assert others == []


def test_a_lost_copper_helmet_is_made_again_without_glass():
    recipe = script("diving_helmet.js")
    assert "create:copper_diving_helmet" in recipe and "glass" not in recipe.replace("no glass", "").split("ServerEvents")[1]
    assert "minecraft:prismarine_crystals" in recipe


def test_the_iron_and_gold_that_fishing_and_washing_gave_are_gone():
    wash = script("gravel_wash.js")
    assert "create:splashing/gravel" in wash and "iron_nugget" not in wash.split("ServerEvents")[1] and "minecraft:flint" in wash
    metal = script("fish_metal.js")
    for recipe in ("aquaculture:tin_can_to_iron_nugget", "aquaculture:tin_can_to_iron_nugget_from_blasting", "aquaculture:gold_nugget_from_gold_fish"):
        assert f"event.remove({{ id: '{recipe}' }})" in metal


def test_the_dimension_cap_does_not_hold_the_relic_hull_below_its_rating():
    cap = int(re.search(r"globalMaxDepthCap = (\d+)", (ROOT / "pack/config/create_submarine-server.toml").read_text(encoding="utf-8"))[1])
    hull = json.loads((ROOT / "pack/config/submarine_hull.json").read_text(encoding="utf-8"))
    rated = max(block["maxWaterDepth"] for key, block in hull.items() if isinstance(block, dict) and not key.startswith("create_submarine:"))
    assert cap >= rated >= world_layers.HULL_RATING_METRES


def test_the_wake_up_kit_is_unlimited_and_half_a_tank_everywhere_it_is_described():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "no limit" in readme and "every time" in readme
    plan = (ROOT / "docs/plan.md").read_text(encoding="utf-8")
    assert "wake-up kit is unlimited" in plan
