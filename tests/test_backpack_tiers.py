"""Sophisticated Backpacks on the pack's tiers: the committed recipe overrides, and the live crafting probe's judgement.

`python3 tools/e2e_run.py recipes` crafts them on a real server (tools/e2e/backpackcheck.py); these read the files."""

from __future__ import annotations

import json

import backpack_tiers as bt
import early_tier
import pack_registry
from e2e import backpackcheck

REGISTRY = set(pack_registry.read_fixture()["items"])
MOD = "sophisticatedbackpacks"
KEPT_EARLY = ("backpack", "copper_backpack", "upgrade_base", "filter_upgrade", "pickup_upgrade", "tank_upgrade", "pump_upgrade")
NEVER_MADE = ("netherite_backpack", "everlasting_upgrade", "inception_upgrade", "alchemy_upgrade", "advanced_alchemy_upgrade",
              "advanced_mob_catcher_upgrade", "xp_pump_upgrade", "stack_upgrade_tier_4", "stack_upgrade_omega_tier")


def recipe(name: str) -> dict:
    return json.loads((bt.OUT / f"{name}.json").read_text(encoding="utf-8"))


def ingredients(name: str) -> set[str]:
    return {value.get("item") or "#" + value["tag"] for value in recipe(name)["key"].values()}


def test_one_file_for_each_recipe_the_tiers_change_and_none_for_the_early_ones():
    assert sorted(path.stem for path in bt.OUT.glob("*.json")) == bt.CHANGED
    assert not set(KEPT_EARLY) & set(bt.CHANGED)
    assert not set(NEVER_MADE) & set(bt.CHANGED)


def test_the_overrides_keep_the_mods_recipe_types_because_they_carry_the_contents():
    for name in ("iron_backpack", "iron_backpack_from_copper", "gold_backpack", "diamond_backpack"):
        assert recipe(name)["type"] == f"{MOD}:backpack_upgrade", name
    for name in bt.LV_UPGRADES + tuple(n for n in bt.MV_UPGRADES if n.startswith(("advanced", "auto_")) and "from_auto" not in n):
        assert recipe(name)["type"] == "sophisticatedcore:upgrade_next_tier", name
    for name in bt.CHANGED:
        assert recipe(name)["neoforge:conditions"], f"{name} lost the mod's enabled condition"


def test_every_override_still_gives_the_item_the_mod_gives():
    for name in bt.CHANGED:
        assert recipe(name)["result"]["id"] == f"{MOD}:" + {"iron_backpack_from_copper": "iron_backpack",
                                                             "advanced_magnet_upgrade_from_basic": "advanced_magnet_upgrade",
                                                             "stack_upgrade_tier_1_from_starter": "stack_upgrade_tier_1",
                                                             "blasting_upgrade_from_smelting_upgrade": "blasting_upgrade",
                                                             "auto_blasting_upgrade_from_auto_smelting_upgrade": "auto_blasting_upgrade",
                                                             }.get(name, name)


def test_iron_needs_steam_age_steel_plates_and_no_iron_at_all():
    for name in ("iron_backpack", "iron_backpack_from_copper", "stack_upgrade_tier_1", "stack_upgrade_tier_1_from_starter",
                 "stack_upgrade_starter_tier_to_tier_1_conversion"):
        assert "gtceu:steel_plate" in ingredients(name), name
        assert not {i for i in ingredients(name) if "iron" in i and "backpack" not in i}, name


def test_gold_needs_an_lv_motor_and_diamond_an_lv_robot_arm_so_chapter_1_can_make_both():
    assert "gtceu:lv_electric_motor" in ingredients("gold_backpack")
    assert "gtceu:lv_robot_arm" in ingredients("diamond_backpack")
    assert "gtceu:mv_electric_motor" not in ingredients("diamond_backpack")
    for name in bt.STACK_LV:
        assert "gtceu:lv_electric_motor" in ingredients(name), name
    for name in bt.STACK_MV:
        assert "gtceu:mv_electric_motor" in ingredients(name), name
    assert "gtceu:lv_electric_motor" in ingredients("advanced_filter_upgrade")
    for name in bt.MV_UPGRADES:
        assert "gtceu:mv_electric_motor" in ingredients(name), name


def test_the_parts_sit_in_the_pattern_and_the_pattern_is_a_grid():
    for name in bt.CHANGED:
        rows = recipe(name)["pattern"]
        assert 1 <= len(rows) <= 3 and len({len(row) for row in rows}) == 1, name
        used = {cell for row in rows for cell in row if cell != " "}
        assert used == set(recipe(name)["key"]), f"{name}: the key and the pattern disagree"


def test_no_changed_recipe_asks_for_an_ender_pearl_a_nether_star_or_netherite_except_the_ones_left_shut():
    for name in bt.CHANGED:
        for item in ingredients(name):
            assert "ender_pearl" not in item and "nether" not in item and "wither" not in item, f"{name} asks for {item}"


def test_the_ender_pearl_upgrades_take_things_the_sea_or_greg_tech_give():
    for name, substitute in bt.PEARL_SUBSTITUTES.items():
        assert substitute["item"] in ingredients(name)
        assert substitute["item"] in REGISTRY
    assert not any(early_tier.is_early_tier(s["item"]) and not s["item"].startswith("gtceu:") for s in bt.PEARL_SUBSTITUTES.values())


def test_every_item_the_overrides_name_is_registered():
    for name in bt.CHANGED:
        for ingredient in recipe(name)["key"].values():
            if "item" in ingredient:
                assert ingredient["item"] in REGISTRY, f"{name}: {ingredient['item']}"


def test_the_overrides_are_what_the_tool_writes_from_the_mods_jar():
    jar = next(iter(sorted((bt.boot_server.SERVER / "mods").glob("sophisticatedbackpacks-*.jar"))), None)
    if jar is None:
        return
    for name, text in bt.expected(jar).items():
        assert (bt.OUT / f"{name}.json").read_text(encoding="utf-8") == text, f"{name} is stale: run tools/backpack_tiers.py --update"


def probe(**overrides) -> dict:
    good = {name: {"recipe": recipe_id, "result": result, "components": "{minecraft:custom_data=>{probe:1b}}"}
            for name, (recipe_id, result, _) in backpackcheck.CRAFTS.items()}
    return {**good, **{name: {"recipe": None} for name in backpackcheck.REFUSED}, **overrides}


def test_the_crafting_probe_passes_when_upgrades_keep_the_marker_and_the_old_recipes_are_gone():
    assert all(ok for _, ok, _ in backpackcheck.judge(probe()))


def test_the_crafting_probe_fails_when_an_upgrade_drops_the_marker():
    bad = probe(iron_to_gold={"recipe": "sophisticatedbackpacks:gold_backpack", "result": "sophisticatedbackpacks:gold_backpack",
                              "components": "{}"})
    assert [name for name, ok, _ in backpackcheck.judge(bad) if not ok] == [
        "crafting iron_to_gold gives sophisticatedbackpacks:gold_backpack by sophisticatedbackpacks:gold_backpack "
        "and keeps the marker its contents would ride on"]


def test_the_crafting_probe_fails_when_an_old_recipe_still_crafts():
    bad = probe(old_basic_to_iron={"recipe": "sophisticatedbackpacks:iron_backpack"})
    assert [name for name, ok, _ in backpackcheck.judge(bad) if not ok] == ["the mod's old recipe (old_basic_to_iron) no longer crafts"]


def test_the_probe_reads_the_last_line_it_logged():
    log = 'noise\n[x] PACKPACK_PROBE {"a": 1}\n[x] PACKPACK_PROBE {"a": 2}\n'
    assert backpackcheck.read_probe(log) == {"a": 2}
    assert backpackcheck.read_probe("nothing") is None
